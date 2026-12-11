# Civic Complaint Management System

A Flask and SQLite web application for citizens to submit and track civic complaints, and for municipal teams to manage assignments, service-level targets, and resolution workflows.

## Roles
- Citizen: register, submit complaints, attach evidence, and track progress.
- Employee: view assigned complaints and update work progress.
- Supervisor: assign complaints, monitor service levels, and escalate overdue work.
- Administrator: manage users, wards, departments, and system-wide reports.

## Technology
- Python and Flask
- SQLite
- HTML, CSS, and JavaScript

## Local setup
1. Create and activate a virtual environment.
2. Install dependencies with pip install -r requirements.txt.
3. Initialize the database with flask --app app.py init-db.
4. Start the application with python app.py.
5. Run automated tests with pytest.

The database schema is stored in app/schema.sql; SQLite foreign-key enforcement is enabled for each connection.
