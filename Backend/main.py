from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import dbhelp
import re

app = FastAPI()

inprogress_orders = {}

@app.post("/")
async def handle_request(request: Request):
    payload = await request.json()
    intent = payload['queryResult']['intent']['displayName']
    parameters = payload['queryResult']['parameters']
    session = payload['session']  # Use full session path from payload

    # Safely handle missing outputContexts
    output_contexts = payload['queryResult'].get('outputContexts', [])

    intent_handler_dict = {
        'view_menu': view_menu,
        'order.add - context: ongoing-order': add_to_order,
        'order.remove - context: ongoing-order': remove_from_order,
        'order.complete - context: ongoing-order': complete_order,
        'track.order - context: ongoing-tracking': track_order
    }

    if intent not in intent_handler_dict:
        return JSONResponse(content={"fulfillmentText": f"Sorry, I don’t recognize the action '{intent}'. Try again!"})

    # Extract session ID and pass session for context management
    session_id = extract_session_id(session)
    return intent_handler_dict[intent](parameters, session_id, session)

def view_menu(parameters: dict, session_id: str, session: str):
    conn = dbhelp.get_db_connection()
    if not conn:
        return JSONResponse(content={"fulfillmentText": "Sorry, I can’t fetch the menu right now."})
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT food_name, price FROM menu")
        menu_items = cursor.fetchall()
        cursor.close()
        conn.close()
        menu_str = "Our menu:\n" + "\n".join([f"{item['food_name']}: ${item['price']}" for item in menu_items])
        return JSONResponse(content={"fulfillmentText": menu_str})
    except Exception as e:
        print(f"Error fetching menu: {e}")
        return JSONResponse(content={"fulfillmentText": "Sorry, I can’t fetch the menu right now."})

def add_to_order(parameters: dict, session_id: str, session: str):
    food_items = parameters.get("food-item", [])
    quantities = parameters.get("number", [])
    if not food_items or len(food_items) != len(quantities):
        fulfillment_text = "Sorry, I didn't understand. Please specify food items and quantities clearly."
    else:
        conn = dbhelp.get_db_connection()
        if not conn:
            fulfillment_text = "Sorry, I can’t process your order right now."
        else:
            try:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT food_name FROM menu")
                valid_items = {item['food_name'] for item in cursor.fetchall()}
                conn.close()
                invalid_items = [item for item in food_items if item not in valid_items]
                if invalid_items:
                    fulfillment_text = f"Sorry, we don't have {', '.join(invalid_items)} on the menu."
                else:
                    new_food_dict = dict(zip(food_items, quantities))
                    if session_id in inprogress_orders:
                        current_food_dict = inprogress_orders[session_id]
                        for item, qty in new_food_dict.items():
                            current_food_dict[item] = current_food_dict.get(item, 0) + qty
                    else:
                        inprogress_orders[session_id] = new_food_dict
                    order_str = get_str_from_food_dict(inprogress_orders[session_id])
                    fulfillment_text = f"So far you have: {order_str}. Do you need anything else?"
            except Exception as e:
                print(f"Error adding to order: {e}")
                fulfillment_text = "Sorry, I can’t process your order right now."

    # Set "ongoing-order" context if order exists
    output_contexts = [{"name": f"{session}/contexts/ongoing-order", "lifespanCount": 5}] if session_id in inprogress_orders else []
    return JSONResponse(content={
        "fulfillmentText": fulfillment_text,
        "outputContexts": output_contexts
    })

def remove_from_order(parameters: dict, session_id: str, session: str):
    if session_id not in inprogress_orders:
        fulfillment_text = "No order found. Please start a new order."
    else:
        food_items = parameters.get("food-item", [])
        current_order = inprogress_orders[session_id]
        removed_items = []
        no_such_items = []
        for item in food_items:
            if item in current_order:
                removed_items.append(item)
                del current_order[item]
            else:
                no_such_items.append(item)
        fulfillment_text = ""
        if removed_items:
            fulfillment_text += f"Removed {', '.join(removed_items)} from your order. "
        if no_such_items:
            fulfillment_text += f"Your order does not have {', '.join(no_such_items)}. "
        if not current_order:
            del inprogress_orders[session_id]
            fulfillment_text += "Your order is now empty!"

    # Set "ongoing-order" context if order still exists
    output_contexts = [{"name": f"{session}/contexts/ongoing-order", "lifespanCount": 5}] if session_id in inprogress_orders else []
    return JSONResponse(content={
        "fulfillmentText": fulfillment_text,
        "outputContexts": output_contexts
    })

def complete_order(parameters: dict, session_id: str, session: str):
    if session_id not in inprogress_orders:
        fulfillment_text = "No order to complete. Please start an order first."
    else:
        order = inprogress_orders[session_id]
        order_id = save_to_db(order)
        if order_id == -1:
            fulfillment_text = "Sorry, I couldn’t process your order due to a backend error. Please try again."
        else:
            order_total = dbhelp.get_total_order_price(order_id)
            if order_total == -1:
                fulfillment_text = "Sorry, I couldn’t calculate your order total."
            else:
                fulfillment_text = f"Awesome. We have placed your order. Here is your order id # {order_id}. Your order total is ${order_total}."
        del inprogress_orders[session_id]
    # Clear "ongoing-order" context
    return JSONResponse(content={
        "fulfillmentText": fulfillment_text,
        "outputContexts": []
    })

def track_order(parameters: dict, session_id: str, session: str):
    order_id = parameters.get('order_id')
    if not order_id:
        fulfillment_text = "Please provide your order ID to track your order."
    else:
        try:
            order_status = dbhelp.get_order_status(int(order_id))
            fulfillment_text = f"The order status for order id: {order_id} is: {order_status}" if order_status else f"No order found with order id: {order_id}"
        except ValueError:
            fulfillment_text = "Please provide a valid order ID."
    return JSONResponse(content={"fulfillmentText": fulfillment_text})

def save_to_db(order: dict):
    next_order_id = dbhelp.get_next_order_id()
    if next_order_id == -1:
        return -1
    for food_item, quantity in order.items():
        rcode = dbhelp.insert_order_item(food_item, quantity, next_order_id)
        if rcode == -1:
            return -1
    dbhelp.insert_order_tracking(next_order_id, "in progress")
    return next_order_id

def get_str_from_food_dict(food_dict: dict):
    result = ", ".join([f"{int(value)} {key}" for key, value in food_dict.items()])
    return result

def extract_session_id(session_str: str):
    # Extract session ID from the full session path
    match = re.search(r"/sessions/(.*?)$", session_str)
    if match:
        return match.group(1)
    return ""