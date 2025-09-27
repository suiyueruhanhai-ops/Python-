import sqlite3
from flask import Flask, request, jsonify
import uuid

# Create a new Flask web application
app = Flask(__name__)

# --- Database setup and helper functions ---
def get_db_connection():
    """
    Connects to the SQLite database.
    If the database file doesn't exist, it will be created.
    """
    conn = sqlite3.connect('bank.db')
    conn.row_factory = sqlite3.Row  # This allows accessing columns by name
    return conn

# Database initialization
def init_db():
    """
    Initializes the database by creating the users table if it doesn't exist.
    """
    conn = get_db_connection()
    # Create the users table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            account_number TEXT NOT NULL UNIQUE,
            balance REAL NOT NULL DEFAULT 0.0
        );
    ''')
    conn.commit()
    conn.close()

# --- API endpoints ---
@app.route('/register', methods=['POST'])
def register():
    """
    Registers a new user.
    Requires 'username' and 'password' in the request body.
    """
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'message': 'Username and password are required'}), 400

    conn = get_db_connection()
    try:
        # Generate a unique account number
        account_number = str(uuid.uuid4().int)[:10]

        conn.execute(
            "INSERT INTO users (username, password, account_number, balance) VALUES (?, ?, ?, ?)",
            (username, password, account_number, 0.0)
        )
        conn.commit()
        return jsonify({
            'message': 'Registration successful',
            'data': {
                'username': username,
                'accountNumber': account_number,
                'balance': 0.0
            }
        }), 200
    except sqlite3.IntegrityError:
        return jsonify({'message': 'Username already exists'}), 409
    except Exception as e:
        return jsonify({'message': f'An error occurred: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/login', methods=['POST'])
def login():
    """
    Authenticates a user.
    Requires 'username' and 'password' in the request body.
    """
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'message': 'Username and password are required'}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT username, account_number FROM users WHERE username = ? AND password = ?",
        (username, password)
    ).fetchone()
    conn.close()

    if user:
        return jsonify({
            'message': 'Login successful',
            'data': {
                'username': user['username'],
                'accountNumber': user['account_number']
            }
        }), 200
    else:
        return jsonify({'message': 'Invalid username or password'}), 401

@app.route('/getBalance', methods=['GET'])
def get_balance():
    """
    Gets the account balance.
    Requires 'accountNumber' in the query parameters.
    """
    account_number = request.args.get('accountNumber')
    if not account_number:
        return jsonify({'message': 'Account number is required'}), 400

    conn = get_db_connection()
    user = conn.execute(
        "SELECT balance FROM users WHERE account_number = ?",
        (account_number,)
    ).fetchone()
    conn.close()

    if user:
        return jsonify({'balance': user['balance']}), 200
    else:
        return jsonify({'message': 'Account not found'}), 404

@app.route('/deposit', methods=['POST'])
def deposit():
    """
    Deposits money into an account.
    Requires 'username' and 'amount' in the request body.
    """
    data = request.get_json()
    username = data.get('username')
    amount = data.get('amount')

    if not username or not amount or amount <= 0:
        return jsonify({'message': 'Invalid username or amount'}), 400

    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE username = ?",
            (amount, username)
        )
        conn.commit()
        return jsonify({'message': 'Deposit successful'}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({'message': f'An error occurred: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/withdraw', methods=['POST'])
def withdraw():
    """
    Withdraws money from an account.
    Requires 'username' and 'amount' in the request body.
    """
    data = request.get_json()
    username = data.get('username')
    amount = data.get('amount')

    if not username or not amount or amount <= 0:
        return jsonify({'message': 'Invalid username or amount'}), 400

    conn = get_db_connection()
    try:
        user = conn.execute(
            "SELECT balance FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        if user and user['balance'] >= amount:
            conn.execute(
                "UPDATE users SET balance = balance - ? WHERE username = ?",
                (amount, username)
            )
            conn.commit()
            return jsonify({'message': 'Withdrawal successful'}), 200
        else:
            return jsonify({'message': 'Insufficient balance or user not found'}), 400
    except Exception as e:
        conn.rollback()
        return jsonify({'message': f'An error occurred: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/transfer', methods=['POST'])
def transfer():
    """
    Transfers money between two accounts.
    Requires 'fromAccount', 'toAccount', and 'amount' in the request body.
    """
    data = request.get_json()
    from_account = data.get('fromAccount')
    to_account = data.get('toAccount')
    amount = data.get('amount')

    if not from_account or not to_account or not amount or amount <= 0:
        return jsonify({'message': 'Invalid transfer data'}), 400

    conn = get_db_connection()
    try:
        # Check if sender has sufficient balance
        sender = conn.execute(
            "SELECT balance FROM users WHERE account_number = ?",
            (from_account,)
        ).fetchone()
        if not sender or sender['balance'] < amount:
            return jsonify({'message': 'Insufficient balance or sender not found'}), 400

        # Check if receiver account exists
        receiver = conn.execute(
            "SELECT * FROM users WHERE account_number = ?",
            (to_account,)
        ).fetchone()
        if not receiver:
            return jsonify({'message': 'Receiver account not found'}), 404

        # Start a transaction to ensure both updates succeed or fail together
        conn.execute("BEGIN")
        conn.execute(
            "UPDATE users SET balance = balance - ? WHERE account_number = ?",
            (amount, from_account)
        )
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE account_number = ?",
            (amount, to_account)
        )
        conn.commit()
        return jsonify({'message': 'Transfer successful'}), 200

    except Exception as e:
        conn.rollback()  # Rollback changes on error
        return jsonify({'message': f'An error occurred: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/delete_user', methods=['POST'])
def delete_user():
    """
    Deletes a user account.
    Requires 'accountNumber' in the request body.
    """
    data = request.get_json()
    account_number = data.get('accountNumber')

    if not account_number:
        return jsonify({'message': 'Account number is required'}), 400

    conn = get_db_connection()
    try:
        conn.execute(
            "DELETE FROM users WHERE account_number = ?",
            (account_number,)
        )
        conn.commit()
        return jsonify({'message': 'User deleted successfully'}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({'message': f'An error occurred: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/update_username', methods=['POST'])
def update_username():
    """
    Updates the username of a user.
    Requires 'accountNumber' and 'newUsername' in the request body.
    """
    data = request.get_json()
    account_number = data.get('accountNumber')
    new_username = data.get('newUsername')

    if not account_number or not new_username:
        return jsonify({'message': 'Account number and new username are required'}), 400
    
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE users SET username = ? WHERE account_number = ?",
            (new_username, account_number)
        )
        conn.commit()
        return jsonify({'message': 'Username updated successfully'}), 200
    except sqlite3.IntegrityError:
        return jsonify({'message': 'Username already exists'}), 409
    except Exception as e:
        conn.rollback()
        return jsonify({'message': f'An error occurred: {str(e)}'}), 500
    finally:
        conn.close()

# Run the app
if __name__ == '__main__':
    init_db()  # Initialize the database on startup
    app.run(host='0.0.0.0', debug=True)
