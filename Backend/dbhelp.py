import mysql.connector
from mysql.connector import Error

def get_db_connection():
    """Establishes and returns a connection to the MySQL database."""
    try:
        connection = mysql.connector.connect(
            host="localhost",
            user="root",  # Replace with your MySQL username
            password="root",  # Replace with your MySQL password
            database="food_order_db"  # Replace with your database name
        )
        return connection
    except Error as e:
        print(f"Error connecting to database: {e}")
        return None

def insert_order_item(food_item: str, quantity: int, order_id: int):
    """Inserts an order item into the database."""
    conn = get_db_connection()
    if not conn:
        return -1
    try:
        cursor = conn.cursor()
        cursor.callproc('insert_order_item', (food_item, quantity, order_id))
        conn.commit()
        cursor.close()
        conn.close()
        print(f"Inserted {quantity} {food_item}(s) for order {order_id}")
        return 1
    except Error as err:
        print(f"Error inserting order item: {err}")
        conn.rollback()
        conn.close()
        return -1

def insert_order_tracking(order_id: int, status: str):
    """Inserts order tracking information into the database."""
    conn = get_db_connection()
    if not conn:
        return -1
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO order_tracking (order_id, status) VALUES (%s, %s)", (order_id, status))
        conn.commit()
        cursor.close()
        conn.close()
        return 1
    except Error as err:
        print(f"Error inserting order tracking: {err}")
        conn.rollback()
        conn.close()
        return -1

def get_total_order_price(order_id: int):
    """Retrieves the total price for an order."""
    conn = get_db_connection()
    if not conn:
        return -1
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT get_total_order_price({order_id})")
        result = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        return result if result is not None else 0
    except Error as err:
        print(f"Error fetching order total: {err}")
        conn.close()
        return -1

def get_next_order_id():
    """Gets the next available order ID."""
    conn = get_db_connection()
    if not conn:
        return -1
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(order_id) FROM orders")
        result = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        return 1 if result is None else result + 1
    except Error as err:
        print(f"Error fetching next order ID: {err}")
        conn.close()
        return -1

def get_order_status(order_id: int):
    """Retrieves the status of an order."""
    conn = get_db_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT status FROM order_tracking WHERE order_id = %s", (order_id,))
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result[0] if result else None
    except Error as err:
        print(f"Error fetching order status: {err}")
        conn.close()
        return None