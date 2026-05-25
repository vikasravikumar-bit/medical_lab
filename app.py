from flask import Flask, render_template, request, redirect, url_for, flash, session
from functools import wraps
import os
import MySQLdb
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'medlab_secret_2024')
# ── Login credentials (change these!) ─────────────────────────
ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'medlab123'

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            flash('Please login first!', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def get_db():
    return MySQLdb.connect(
        host=os.environ.get('MYSQL_HOST', 'localhost'),
        user=os.environ.get('MYSQL_USER', 'root'),
        passwd=os.environ.get('MYSQL_PASSWORD', 'root123'),
        db=os.environ.get('MYSQL_DB', 'medical_lab')
    )
def query(sql, args=(), one=False, commit=False):
    db = get_db()
    cur = db.cursor()
    cur.execute(sql, args)
    if commit:
        db.commit()
        db.close()
        return None
    rv = cur.fetchone() if one else cur.fetchall()
    db.close()
    return rv
# ── Auth ───────────────────────────────────────────────────────
@app.route('/login', methods=['GET','POST'])
def login():
    if session.get('logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['logged_in'] = True
            session['username'] = username
            flash('Welcome back!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Wrong username or password!', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully!', 'success')
    return redirect(url_for('login'))

# ── Dashboard ──────────────────────────────────────────────────
@app.route('/')
@login_required
def dashboard():
    patients  = query("SELECT COUNT(*) FROM Patient", one=True)[0]
    pending   = query("SELECT COUNT(*) FROM Result WHERE status='Pending'", one=True)[0]
    completed = query("SELECT COUNT(*) FROM Result WHERE status='Completed'", one=True)[0]
    revenue   = query("SELECT COALESCE(SUM(amount),0) FROM Bill WHERE paid=1", one=True)[0]
    unpaid    = query("SELECT COALESCE(SUM(amount),0) FROM Bill WHERE paid=0", one=True)[0]
    recent    = query("""
        SELECT p.name, t.test_name, r.booked_date, r.status
        FROM Result r
        JOIN Patient p ON r.patient_id=p.patient_id
        JOIN Test t    ON r.test_id=t.test_id
        ORDER BY r.booked_date DESC LIMIT 5
    """)
    return render_template('dashboard.html',
        patients=patients, pending=pending, completed=completed,
        revenue=revenue, unpaid=unpaid, recent=recent)

# ── Patients ───────────────────────────────────────────────────
@app.route('/patients')
@login_required
def patients():
    data = query("SELECT * FROM Patient ORDER BY created_at DESC")
    return render_template('patients.html', patients=data)

@app.route('/patients/add', methods=['GET','POST'])
@login_required
def add_patient():
    if request.method == 'POST':
        query("INSERT INTO Patient (name,age,gender,phone,email,address) VALUES (%s,%s,%s,%s,%s,%s)",
              (request.form['name'], request.form['age'], request.form['gender'],
               request.form['phone'], request.form['email'], request.form['address']), commit=True)
        flash('Patient added successfully!', 'success')
        return redirect(url_for('patients'))
    return render_template('add_patient.html')

@app.route('/patients/edit/<int:pid>', methods=['GET','POST'])
@login_required
def edit_patient(pid):
    if request.method == 'POST':
        query("UPDATE Patient SET name=%s, age=%s, gender=%s, phone=%s, email=%s, address=%s WHERE patient_id=%s",
              (request.form['name'], request.form['age'], request.form['gender'],
               request.form['phone'], request.form['email'], request.form['address'], pid), commit=True)
        flash('Patient updated successfully!', 'success')
        return redirect(url_for('patients'))
    patient = query("SELECT * FROM Patient WHERE patient_id=%s", (pid,), one=True)
    return render_template('edit_patient.html', patient=patient)

@app.route('/patients/delete/<int:pid>', methods=['POST'])
@login_required
def delete_patient(pid):
    try:
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT result_id FROM Result WHERE patient_id=%s", (pid,))
        result_ids = [row[0] for row in cur.fetchall()]
        for rid in result_ids:
            cur.execute("DELETE FROM Bill WHERE result_id=%s", (rid,))
        cur.execute("DELETE FROM Result WHERE patient_id=%s", (pid,))
        cur.execute("DELETE FROM Bill WHERE patient_id=%s", (pid,))
        cur.execute("DELETE FROM Patient WHERE patient_id=%s", (pid,))
        db.commit()
        db.close()
        flash('Patient deleted successfully!', 'success')
    except Exception as e:
        flash(f'Error deleting patient: {str(e)}', 'error')
    return redirect(url_for('patients'))

@app.route('/patients/<int:pid>')
@login_required
def patient_history(pid):
    patient = query("SELECT * FROM Patient WHERE patient_id=%s", (pid,), one=True)
    history = query("""
        SELECT t.test_name, r.booked_date, r.result_date, r.result_value,
               r.status, r.result_id, b.amount, b.paid
        FROM Result r
        JOIN Test t ON r.test_id=t.test_id
        LEFT JOIN Bill b ON b.result_id=r.result_id
        WHERE r.patient_id=%s ORDER BY r.booked_date DESC
    """, (pid,))
    return render_template('patient_history.html', patient=patient, history=history)

# ── Tests ──────────────────────────────────────────────────────
@app.route('/tests')
@login_required
def tests():
    data = query("SELECT * FROM Test ORDER BY test_name")
    return render_template('tests.html', tests=data)

@app.route('/tests/add', methods=['GET','POST'])
@login_required
def add_test():
    if request.method == 'POST':
        query("INSERT INTO Test (test_name,description,price,normal_range,turnaround_days) VALUES (%s,%s,%s,%s,%s)",
              (request.form['test_name'], request.form['description'], request.form['price'],
               request.form['normal_range'], request.form['turnaround_days']), commit=True)
        flash('Test added!', 'success')
        return redirect(url_for('tests'))
    return render_template('add_test.html')

@app.route('/tests/edit/<int:tid>', methods=['GET','POST'])
@login_required
def edit_test(tid):
    if request.method == 'POST':
        query("UPDATE Test SET test_name=%s, description=%s, price=%s, normal_range=%s, turnaround_days=%s WHERE test_id=%s",
              (request.form['test_name'], request.form['description'], request.form['price'],
               request.form['normal_range'], request.form['turnaround_days'], tid), commit=True)
        flash('Test updated!', 'success')
        return redirect(url_for('tests'))
    test = query("SELECT * FROM Test WHERE test_id=%s", (tid,), one=True)
    return render_template('edit_test.html', test=test)

@app.route('/tests/delete/<int:tid>', methods=['POST'])
@login_required
def delete_test(tid):
    try:
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT result_id FROM Result WHERE test_id=%s", (tid,))
        result_ids = [row[0] for row in cur.fetchall()]
        for rid in result_ids:
            cur.execute("DELETE FROM Bill WHERE result_id=%s", (rid,))
        cur.execute("DELETE FROM Result WHERE test_id=%s", (tid,))
        cur.execute("DELETE FROM Test WHERE test_id=%s", (tid,))
        db.commit()
        db.close()
        flash('Test deleted successfully!', 'success')
    except Exception as e:
        flash(f'Error deleting test: {str(e)}', 'error')
    return redirect(url_for('tests'))

# ── Bookings ───────────────────────────────────────────────────
@app.route('/bookings')
@login_required
def bookings():
    status_filter = request.args.get('status', 'all')
    if status_filter == 'all':
        data = query("""
            SELECT r.result_id, p.name, t.test_name, lt.name AS tech,
                   r.booked_date, r.status
            FROM Result r
            JOIN Patient p ON r.patient_id=p.patient_id
            JOIN Test t    ON r.test_id=t.test_id
            LEFT JOIN LabTechnician lt ON r.tech_id=lt.tech_id
            ORDER BY r.booked_date DESC
        """)
    else:
        data = query("""
            SELECT r.result_id, p.name, t.test_name, lt.name AS tech,
                   r.booked_date, r.status
            FROM Result r
            JOIN Patient p ON r.patient_id=p.patient_id
            JOIN Test t    ON r.test_id=t.test_id
            LEFT JOIN LabTechnician lt ON r.tech_id=lt.tech_id
            WHERE r.status=%s ORDER BY r.booked_date DESC
        """, (status_filter,))
    return render_template('bookings.html', bookings=data, filter=status_filter)

@app.route('/bookings/add', methods=['GET','POST'])
@login_required
def book_test():
    if request.method == 'POST':
        pid  = request.form['patient_id']
        tid  = request.form['test_id']
        tech = request.form['tech_id']
        query("INSERT INTO Result (patient_id,test_id,tech_id) VALUES (%s,%s,%s)",
              (pid, tid, tech or None), commit=True)
        res   = query("SELECT result_id FROM Result WHERE patient_id=%s ORDER BY booked_date DESC LIMIT 1", (pid,), one=True)
        price = query("SELECT price FROM Test WHERE test_id=%s", (tid,), one=True)[0]
        query("INSERT INTO Bill (patient_id,result_id,amount) VALUES (%s,%s,%s)",
              (pid, res[0], price), commit=True)
        flash('Test booked and bill created!', 'success')
        return redirect(url_for('bookings'))
    patients_list = query("SELECT patient_id, name FROM Patient ORDER BY name")
    tests_list    = query("SELECT test_id, test_name, price FROM Test ORDER BY test_name")
    techs_list    = query("SELECT tech_id, name FROM LabTechnician ORDER BY name")
    return render_template('book_test.html',
        patients=patients_list, tests=tests_list, techs=techs_list)

@app.route('/bookings/result/<int:rid>', methods=['GET','POST'])
@login_required
def enter_result(rid):
    if request.method == 'POST':
        query("""UPDATE Result SET result_value=%s, remarks=%s,
                 result_date=%s, status='Completed', tech_id=%s
                 WHERE result_id=%s""",
              (request.form['result_value'], request.form['remarks'],
               datetime.now(), request.form['tech_id'], rid), commit=True)
        flash('Result saved!', 'success')
        return redirect(url_for('bookings'))
    booking = query("""
        SELECT r.*, p.name AS pname, t.test_name, t.normal_range
        FROM Result r JOIN Patient p ON r.patient_id=p.patient_id
                      JOIN Test t    ON r.test_id=t.test_id
        WHERE r.result_id=%s
    """, (rid,), one=True)
    techs = query("SELECT tech_id, name FROM LabTechnician")
    return render_template('enter_result.html', booking=booking, techs=techs)

@app.route('/bookings/cancel/<int:rid>', methods=['POST'])
@login_required
def cancel_booking(rid):
    try:
        query("UPDATE Result SET status='Cancelled' WHERE result_id=%s", (rid,), commit=True)
        flash('Booking cancelled!', 'success')
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
    return redirect(url_for('bookings'))

@app.route('/bookings/delete/<int:rid>', methods=['POST'])
@login_required
def delete_booking(rid):
    try:
        db = get_db()
        cur = db.cursor()
        cur.execute("DELETE FROM Bill WHERE result_id=%s", (rid,))
        cur.execute("DELETE FROM Result WHERE result_id=%s", (rid,))
        db.commit()
        db.close()
        flash('Booking deleted successfully!', 'success')
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
    return redirect(url_for('bookings'))

# ── Billing ────────────────────────────────────────────────────
@app.route('/billing')
@login_required
def billing():
    data = query("""
        SELECT b.bill_id, p.name, t.test_name, b.amount,
               b.paid, b.payment_mode, b.created_at, b.payment_date
        FROM Bill b
        JOIN Patient p ON b.patient_id=p.patient_id
        JOIN Result r  ON b.result_id=r.result_id
        JOIN Test t    ON r.test_id=t.test_id
        ORDER BY b.created_at DESC
    """)
    return render_template('billing.html', bills=data)

@app.route('/billing/pay/<int:bid>', methods=['POST'])
@login_required
def mark_paid(bid):
    mode = request.form.get('payment_mode','Cash')
    query("UPDATE Bill SET paid=1, payment_date=%s, payment_mode=%s WHERE bill_id=%s",
          (datetime.now(), mode, bid), commit=True)
    flash('Payment recorded!', 'success')
    return redirect(url_for('billing'))

@app.route('/billing/delete/<int:bid>', methods=['POST'])
@login_required
def delete_bill(bid):
    try:
        query("DELETE FROM Bill WHERE bill_id=%s", (bid,), commit=True)
        flash('Bill deleted successfully!', 'success')
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
    return redirect(url_for('billing'))

# ── Reports ────────────────────────────────────────────────────
@app.route('/reports')
@login_required
def reports():
    revenue = query("""
        SELECT DATE(created_at) AS date,
               SUM(amount) AS total,
               SUM(CASE WHEN paid=1 THEN amount ELSE 0 END) AS collected,
               SUM(CASE WHEN paid=0 THEN amount ELSE 0 END) AS pending
        FROM Bill GROUP BY DATE(created_at) ORDER BY date DESC
    """)
    popular = query("""
        SELECT t.test_name, COUNT(*) AS bookings, SUM(b.amount) AS revenue
        FROM Result r JOIN Test t ON r.test_id=t.test_id
                      JOIN Bill b ON b.result_id=r.result_id
        GROUP BY t.test_name ORDER BY bookings DESC
    """)
    pending_results = query("""
        SELECT p.name, t.test_name, r.booked_date,
               DATEDIFF(NOW(), r.booked_date) AS days_pending
        FROM Result r JOIN Patient p ON r.patient_id=p.patient_id
                      JOIN Test t    ON r.test_id=t.test_id
        WHERE r.status='Pending' ORDER BY r.booked_date ASC
    """)
    return render_template('reports.html',
        revenue=revenue, popular=popular, pending_results=pending_results)

# ── Technicians ────────────────────────────────────────────────
@app.route('/technicians')
@login_required
def technicians():
    data = query("SELECT * FROM LabTechnician ORDER BY name")
    return render_template('technicians.html', techs=data)

@app.route('/technicians/add', methods=['GET','POST'])
@login_required
def add_technician():
    if request.method == 'POST':
        query("INSERT INTO LabTechnician (name,specialization,phone,email,joined_date) VALUES (%s,%s,%s,%s,%s)",
              (request.form['name'], request.form['specialization'],
               request.form['phone'], request.form['email'], request.form['joined_date']), commit=True)
        flash('Technician added!', 'success')
        return redirect(url_for('technicians'))
    return render_template('add_technician.html')

@app.route('/technicians/edit/<int:tid>', methods=['GET','POST'])
@login_required
def edit_technician(tid):
    if request.method == 'POST':
        query("UPDATE LabTechnician SET name=%s, specialization=%s, phone=%s, email=%s, joined_date=%s WHERE tech_id=%s",
              (request.form['name'], request.form['specialization'], request.form['phone'],
               request.form['email'], request.form['joined_date'], tid), commit=True)
        flash('Technician updated!', 'success')
        return redirect(url_for('technicians'))
    tech = query("SELECT * FROM LabTechnician WHERE tech_id=%s", (tid,), one=True)
    return render_template('edit_technician.html', tech=tech)

@app.route('/technicians/delete/<int:tid>', methods=['POST'])
@login_required
def delete_technician(tid):
    try:
        db = get_db()
        cur = db.cursor()
        cur.execute("UPDATE Result SET tech_id=NULL WHERE tech_id=%s", (tid,))
        cur.execute("DELETE FROM LabTechnician WHERE tech_id=%s", (tid,))
        db.commit()
        db.close()
        flash('Technician deleted successfully!', 'success')
    except Exception as e:
        flash(f'Error deleting technician: {str(e)}', 'error')
    return redirect(url_for('technicians'))

# ── Query Runner ───────────────────────────────────────────────
@app.route('/query', methods=['GET', 'POST'])
@login_required
def query_runner():
    results = None
    columns = None
    error = None
    sql = ''
    preset_queries = [
        {'title': '1. SELECT - All Patients',
         'sql': "SELECT * FROM Patient"},
        {'title': '2. SELECT WHERE - Pending Results',
         'sql': "SELECT * FROM Result WHERE status = 'Pending'"},
        {'title': '3. INSERT - Add New Patient',
         'sql': "INSERT INTO Patient (name, age, gender, phone, email, address) VALUES ('Test Patient', 25, 'Male', '9999999999', 'test@email.com', 'Bengaluru')"},
        {'title': '4. UPDATE - Mark Result Completed',
         'sql': "UPDATE Result SET status = 'Completed', result_value = '98 mg/dL' WHERE result_id = 3"},
        {'title': '5. DELETE - Remove Test Patient',
         'sql': "DELETE FROM Patient WHERE name = 'Test Patient'"},
        {'title': '6. JOIN - Patient with Test Details',
         'sql': "SELECT p.name AS Patient, t.test_name AS Test, t.price AS Price, r.status AS Status FROM Result r JOIN Patient p ON r.patient_id = p.patient_id JOIN Test t ON r.test_id = t.test_id"},
        {'title': '7. JOIN - Bills with Patient and Test',
         'sql': "SELECT b.bill_id, p.name AS Patient, t.test_name AS Test, b.amount AS Amount, CASE WHEN b.paid=1 THEN 'Paid' ELSE 'Unpaid' END AS Payment_Status FROM Bill b JOIN Patient p ON b.patient_id = p.patient_id JOIN Result r ON b.result_id = r.result_id JOIN Test t ON r.test_id = t.test_id"},
        {'title': '8. GROUP BY - Total Tests Per Patient',
         'sql': "SELECT p.name AS Patient, COUNT(r.result_id) AS Total_Tests FROM Patient p JOIN Result r ON p.patient_id = r.patient_id GROUP BY p.name"},
        {'title': '9. HAVING - Patients with More Than 1 Test',
         'sql': "SELECT p.name AS Patient, COUNT(r.result_id) AS Total_Tests FROM Patient p JOIN Result r ON p.patient_id = r.patient_id GROUP BY p.name HAVING COUNT(r.result_id) > 1"},
        {'title': '10. ORDER BY - Most Expensive Tests',
         'sql': "SELECT test_name AS Test, price AS Price, turnaround_days AS Days FROM Test ORDER BY price DESC"},
        {'title': '11. AGGREGATE - Revenue Summary',
         'sql': "SELECT COUNT(*) AS Total_Bills, SUM(amount) AS Total_Revenue, SUM(CASE WHEN paid=1 THEN amount ELSE 0 END) AS Collected, SUM(CASE WHEN paid=0 THEN amount ELSE 0 END) AS Pending FROM Bill"},
        {'title': '12. UNION - Patients and Technicians',
         'sql': "SELECT name, phone, 'Patient' AS Role FROM Patient UNION SELECT name, phone, 'Technician' AS Role FROM LabTechnician"},
        {'title': '13. SUBQUERY - Tests Costlier Than Average',
         'sql': "SELECT test_name AS Test, price AS Price FROM Test WHERE price > (SELECT AVG(price) FROM Test)"},
        {'title': '14. INTERSECT - Patients Who Have Bills',
         'sql': "SELECT DISTINCT p.name AS Patient, p.phone FROM Patient p JOIN Bill b ON p.patient_id = b.patient_id"},
        {'title': '15. GROUP BY + HAVING - Tests Booked More Than Once',
         'sql': "SELECT t.test_name AS Test, COUNT(*) AS Times_Booked FROM Result r JOIN Test t ON r.test_id = t.test_id GROUP BY t.test_name HAVING COUNT(*) > 1 ORDER BY Times_Booked DESC"},
    ]
    if request.method == 'POST':
        sql = request.form.get('sql', '').strip()
        if sql:
            try:
                db = get_db()
                cur = db.cursor()
                cur.execute(sql)
                if cur.description:
                    columns = [desc[0] for desc in cur.description]
                    results = cur.fetchall()
                else:
                    db.commit()
                    columns = ['Message']
                    results = [('Query executed successfully!',)]
                db.close()
            except Exception as e:
                error = str(e)
    return render_template('query_runner.html',
        results=results, columns=columns,
        error=error, sql=sql,
        preset_queries=preset_queries)

if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5000)