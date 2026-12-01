"""Clearly labelled fictional sample data for Stage 1 demonstration."""

POPULAR_CAKES = [
    {
        "name": "Velvet Cocoa Truffle Cake",
        "category": "Signature Chocolate",
        "price_display": "₹1,250.00 (Fictional Demo)",
        "size_note": "1 kg • Serves 8–10",
        "description": (
            "Rich dark cocoa sponge layered with whipped chocolate ganache "
            "and toasted hazelnut crunch."
        ),
        "accent_class": "cake-card-cocoa",
        "badge": "Demo Bestseller",
    },
    {
        "name": "Strawberry Vanilla Cloud",
        "category": "Fresh Fruit & Cream",
        "price_display": "₹950.00 (Fictional Demo)",
        "size_note": "1 kg • Serves 8–10",
        "description": (
            "Madagascar vanilla chiffon filled with mascarpone chantilly "
            "and macerated strawberries."
        ),
        "accent_class": "cake-card-blush",
        "badge": "Fictional Sample",
    },
    {
        "name": "Salted Caramel Espresso Tier",
        "category": "Celebration Classics",
        "price_display": "₹1,350.00 (Fictional Demo)",
        "size_note": "1 kg • Serves 10–12",
        "description": (
            "Roasted espresso sponge balanced with house-style salted caramel "
            "buttercream drizzle."
        ),
        "accent_class": "cake-card-caramel",
        "badge": "Fictional Sample",
    },
    {
        "name": "Pistachio Rosewater Delight",
        "category": "Artisan Pastels",
        "price_display": "₹1,650.00 (Fictional Demo)",
        "size_note": "1 kg • Serves 8–10",
        "description": (
            "Delicate pistachio sponge finished with pastel rosewater cream "
            "and crushed roasted pistachios."
        ),
        "accent_class": "cake-card-pistachio",
        "badge": "Fictional Sample",
    },
]

BAKERY_SERVICES = [
    {
        "icon": "bi-cake2",
        "title": "Custom Celebration Cakes",
        "description": (
            "Birthdays, anniversaries, baby showers, and weddings crafted to "
            "your chosen flavour, weight, and custom message."
        ),
    },
    {
        "icon": "bi-chat-heart",
        "title": "24/7 Website & WhatsApp AI",
        "description": (
            "Instant, accurate answers on flavours, pricing, and pickup or "
            "delivery windows from one unified bakery knowledge base."
        ),
    },
    {
        "icon": "bi-shield-check",
        "title": "Owner-Verified Approvals",
        "description": (
            "Every custom order request is reviewed and approved by the "
            "bakery owner before baking begins—never guesswork."
        ),
    },
    {
        "icon": "bi-truck",
        "title": "Scheduled Pickup & Local Delivery",
        "description": (
            "Choose convenient in-store counter pickup or temperature-safe "
            "local delivery with live order status tracking."
        ),
    },
]

ORDERING_STEPS = [
    {
        "step": "01",
        "title": "Chat on Website or WhatsApp",
        "description": (
            "Browse popular cakes or message the BakeFlow AI assistant to "
            "explore verified flavours, sizes, and demo prices."
        ),
    },
    {
        "step": "02",
        "title": "Share Your Custom Cake Details",
        "description": (
            "Tell us your occasion, sponge flavour, weight, cake message, "
            "date, and whether you prefer pickup or delivery."
        ),
    },
    {
        "step": "03",
        "title": "Owner Reviews & Approves",
        "description": (
            "Your request enters our queue as Pending Approval so our baker "
            "can confirm kitchen capacity and final details."
        ),
    },
    {
        "step": "04",
        "title": "Track Fresh Preparation",
        "description": (
            "Receive updates when your order is confirmed, being baked, "
            "ready for pickup, or out for delivery."
        ),
    },
]

AI_SAMPLE_CONVERSATION = [
    {
        "sender": "customer",
        "channel": "Website / WhatsApp",
        "text": "Hi! Can I order a 1 kg chocolate birthday cake for Saturday?",
    },
    {
        "sender": "assistant",
        "channel": "BakeFlow AI",
        "text": (
            "Hello! Welcome to BakeFlow Demo Bakery. Our Velvet Cocoa Truffle "
            "Cake (1 kg, serves 8–10) is ₹1,250.00 (fictional demo price). "
            "Would you like to customize the cake message and choose pickup or delivery?"
        ),
    },
    {
        "sender": "customer",
        "channel": "Website / WhatsApp",
        "text": "Yes please, 'Happy Birthday Maya' and pickup at 4:00 PM.",
    },
    {
        "sender": "assistant",
        "channel": "BakeFlow AI",
        "text": (
            "Got it! Once submitted, your order request is saved as Pending Approval "
            "and sent to the bakery owner to confirm."
        ),
    },
]
