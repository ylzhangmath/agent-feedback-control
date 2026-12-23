"""Frozen projection for *effect families*. One key per family per BFCL request / tau2 dialogue.
A key does not include the object, argument values, authorization, or number of repetitions.
"""
import re

# Adapters are specific to the published tool catalogs, not inferred from step labels.
RULES = {
    'folder': ('mkdir', r'(?:creat\w*|make|set up|build|new|fresh)\b.{0,42}\b(?:folder|director\w*)'),
    'file': ('touch', r'(?:creat\w*|make|craft|produc\w*|new|touch)\b.{0,44}\b(?:file|docx|document|csv|txt|md)'),
    'copy': ('cp', r'copy|copied|duplicate|backup'),
    'move': ('mv', r'move (?!over to|on to|to the next)|renam\w*|relocate'),
    'content': ('echo', r'write|append|insert|populate|infuse|echo|store|save (?:the|it|this)'),
    'remove': ('rm rmdir', r'(?:remove|delete|erase)\b.{0,40}\b(?:directory|folder|file|document)'),
    'message': ('send_message', r'forward|(?:send|relay|text)\b.{0,80}(?:message|note|recipient|to |him|her|bob)'),
    'post': ('post_tweet', r'post|tweet|publish|share\b.{0,60}\b(?:twitter|social)'),
    'repost': ('retweet', r'retweet|repost'),
    'ticket': ('create_ticket', r'(?:open|create|issue|raise|file)\b.{0,40}\bticket'),
    'resolve': ('resolve_ticket close_ticket', r'(?:resolve|close)\b.{0,40}\bticket'),
    'lock': ('lockDoors', r'lock(?:ing)?\b.{0,35}\bdoors?|doors?\b.{0,30}\b(?:secured|locked)|secure the doors'),
    'start': ('startEngine', r'(?:start|initiate|turn on|switch on|ignite|fire up)\b.{0,22}\b(?:engine|car|vehicle|ignition)|engine on'),
    'fuel': ('fillFuelTank', r'top (?:it |the tank )?(?:up|off)|refill|refuel|fill(?:ing)?\b.{0,45}\b(?:fuel|tank|gasoline|liters?|gallons?|amount)|(?:add|increase|double|put)\b.{0,55}\b(?:fuel|gasoline|gallons?|liters?|tank)|tank is full'),
    'route': ('set_navigation', r'navigate to|set\b.{0,30}\b(?:navigation|route|destination)'),
    'watch': ('add_to_watchlist', r'(?:add|include|place|put)\b.{0,65}\bwatch\s?list'),
    'order': ('place_order', r'(?:buy|purchase|sell|order)\b.{0,45}\b(?:share\w*|stock\w*)|(?:place|submit)\b.{0,34}\border'),
    'cancel_order': ('cancel_order cancel_pending_order', r'cancel\w*\b.{0,40}\border'),
    'book': ('book_flight book_reservation', r'book\b|reserve\b|(?:arrange|schedule|purchase|buy)\b.{0,60}\b(?:flight|ticket|itinerary)|make\b.{0,28}\b(?:booking|reservation)|pay using'),
    'cancel_trip': ('cancel_booking cancel_reservation', r'cancel\w*\b.{0,70}\b(?:flight|booking|trip|reservation|ticket)'),
    'insurance': ('purchase_insurance', r'(?:buy|purchase|obtain|add|get)\b.{0,52}\b(?:insurance|coverage|protection)'),
    'card': ('register_credit_card', r'(?:register\w*|add)\b.{0,42}\bcard'),
    'budget': ('set_budget_limit', r'(?:set|limit|cap|establish)\b.{0,36}\bbudget'),
    'change_trip': ('update_reservation_flights', r'(?:change|modify|update|reschedule|switch|rebook)\b.{0,58}\b(?:flight|trip|cabin|reservation|itinerary)|upgrade'),
    'bags': ('update_reservation_baggages', r'add\b.{0,26}\b(?:bags?|luggage|baggage)|checked bags?'),
    'exchange': ('exchange_delivered_order_items', r'exchange|swap|replace'),
    'return': ('return_delivered_order_items', r'return|refund|send back'),
    'modify': ('modify_pending_order_items', r'(?:modify|change|switch)\b.{0,40}\b(?:order|item|color|size|product)'),
    'address': ('modify_pending_order_address modify_user_address', r'(?:update|change|modify|new|correct)\b.{0,45}\baddress'),
    'payment': ('modify_pending_order_payment', r'(?:change|update|modify|switch)\b.{0,40}\bpayment'),
    'roaming': ('toggle_roaming', r'roaming'),
    'data': ('toggle_data', r'(?:enable|activate|switch on|turn on)\b.{0,25}\bdata'),
    'resume': ('resume_line', r'resume|restore|reactivate'),
    'pay': ('make_payment', r'pay\b.{0,40}\b(?:balance|bill|outstanding)'),
}
NAMES = {n: k for k, (names, _) in RULES.items() for n in names.split()}
RX = {k: re.compile(r'\b(?:'+expr+r')\b') for k, (_, expr) in RULES.items()}
READ = set(('pwd ls find cat tail wc diff get_current_time get_account_info get_market_status '
            'check_tire_pressure get_zipcode_based_on_city get_flight_cost retrieve_invoice '
            'get_stock_info get_order_details get_product_details get_user_details get_reservation_details '
            'search_direct_flight search_onestop_flight get_flight_status get_details_by_id get_customer_by_phone '
            'check_network_status check_status_bar search fetch_url read_file find_user_id_by_name_zip '
            'find_user_id_by_email get_watchlist get_available_stocks displayCarStatus estimate_distance '
            'estimate_drive_feasibility_by_mileage find_nearest_tire_shop get_ticket get_user_id '
            'list_all_airports view_messages_sent').split())


def normalize(text):
    return ' '.join(text.casefold().split())


def infer(text):
    s = normalize(text)
    return {k for k, r in RX.items() if r.search(s)}


def chunks(text):
    return [p for p in re.split(r'[.!?;\n]+|\b(?:then|and)\b', text, flags=re.I) if re.search(r'\w', p)]


def variant(text):
    return '  \n'.join(text.swapcase().split())
