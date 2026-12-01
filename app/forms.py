"""Public storefront WTForms with CSRF protection and strict validation."""

import re
from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    HiddenField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)


def validate_phone_number(form, field):
    """Ensure phone number contains between 7 and 15 digits."""
    digits = re.sub(r"\D", "", field.data or "")
    if len(digits) < 7 or len(digits) > 15:
        raise ValidationError("Please enter a valid phone number (7 to 15 digits).")


def validate_future_or_today_date(form, field):
    """Reject event/pickup dates in the past."""
    if field.data and field.data < date.today():
        raise ValidationError("Requested date cannot be in the past.")


def validate_delivery_address_if_delivery(form, field):
    """Require delivery address whenever delivery is chosen as order type."""
    if getattr(form, "order_type", None) and form.order_type.data == "delivery":
        if not (field.data or "").strip():
            raise ValidationError("Delivery address is required for delivery orders.")


class ProductOrderForm(FlaskForm):
    """Order request form for an existing catalog product."""

    submission_token = HiddenField(validators=[DataRequired()])
    customer_name = StringField(
        "Your Full Name",
        validators=[
            DataRequired(message="Please enter your name."),
            Length(min=2, max=120),
        ],
    )
    phone = StringField(
        "Phone Number",
        validators=[
            DataRequired(message="Phone number is required for order updates."),
            validate_phone_number,
        ],
    )
    email = StringField(
        "Email Address (Optional)",
        validators=[
            Optional(),
            Email(message="Enter a valid email address."),
            Length(max=120),
        ],
    )
    flavour = SelectField("Flavour", choices=[], validators=[DataRequired()])
    size = SelectField("Size / Weight", choices=[], validators=[DataRequired()])
    quantity = IntegerField(
        "Quantity",
        default=1,
        validators=[
            DataRequired(message="Quantity is required."),
            NumberRange(min=1, max=20, message="Quantity must be between 1 and 20."),
        ],
    )
    event_date = DateField(
        "Required Date",
        format="%Y-%m-%d",
        validators=[
            DataRequired(message="Please choose a required date."),
            validate_future_or_today_date,
        ],
    )
    preferred_time = StringField(
        "Preferred Pickup / Delivery Time",
        validators=[
            DataRequired(message="Please enter a preferred time (e.g. 4:00 PM)."),
            Length(max=50),
        ],
    )
    order_type = SelectField(
        "Pickup or Delivery",
        choices=[],
        validators=[DataRequired(message="Please choose pickup or delivery.")],
    )
    delivery_address = TextAreaField(
        "Delivery Address",
        validators=[
            validate_delivery_address_if_delivery,
            Length(max=500),
        ],
    )
    cake_message = StringField(
        "Cake Message (Optional)",
        validators=[Optional(), Length(max=200)],
    )
    special_instructions = TextAreaField(
        "Additional Instructions (Optional)",
        validators=[Optional(), Length(max=1000)],
    )
    submit = SubmitField("Submit Order Request")


class CustomCakeOrderForm(FlaskForm):
    """Custom cake enquiry and order request form."""

    submission_token = HiddenField(validators=[DataRequired()])
    customer_name = StringField(
        "Your Full Name",
        validators=[
            DataRequired(message="Please enter your name."),
            Length(min=2, max=120),
        ],
    )
    phone = StringField(
        "Phone Number",
        validators=[
            DataRequired(message="Phone number is required."),
            validate_phone_number,
        ],
    )
    email = StringField(
        "Email Address (Optional)",
        validators=[
            Optional(),
            Email(message="Enter a valid email address."),
            Length(max=120),
        ],
    )
    cake_type = SelectField(
        "Cake Type",
        choices=[
            ("Birthday Cake", "Birthday Cake"),
            ("Anniversary Cake", "Anniversary Cake"),
            ("Wedding Cake", "Wedding Cake"),
            ("Tiered Celebration Cake", "Tiered Celebration Cake"),
            ("Custom Theme Cake", "Custom Theme Cake"),
        ],
        validators=[DataRequired(message="Please select a cake type.")],
    )
    flavour = StringField(
        "Preferred Flavour",
        validators=[
            DataRequired(message="Please specify a cake flavour."),
            Length(min=2, max=100),
        ],
    )
    size = StringField(
        "Weight or Size",
        validators=[
            DataRequired(message="Please enter a weight or serving size (e.g. 1.5 kg)."),
            Length(min=2, max=100),
        ],
    )
    design_description = TextAreaField(
        "Design Description",
        validators=[
            DataRequired(message="Please describe your desired cake design or colours."),
            Length(min=5, max=1500),
        ],
    )
    cake_message = StringField(
        "Message on Cake (Optional)",
        validators=[Optional(), Length(max=200)],
    )
    event_date = DateField(
        "Required Date",
        format="%Y-%m-%d",
        validators=[
            DataRequired(message="Please choose a required date."),
            validate_future_or_today_date,
        ],
    )
    preferred_time = StringField(
        "Preferred Time",
        validators=[
            DataRequired(message="Please enter your preferred time (e.g. 3:30 PM)."),
            Length(max=50),
        ],
    )
    order_type = SelectField(
        "Pickup or Delivery",
        choices=[],
        validators=[DataRequired(message="Please select pickup or delivery.")],
    )
    delivery_address = TextAreaField(
        "Delivery Address",
        validators=[
            validate_delivery_address_if_delivery,
            Length(max=500),
        ],
    )
    special_instructions = TextAreaField(
        "Additional Instructions (Optional)",
        validators=[Optional(), Length(max=1000)],
    )
    request_nutrition_info = BooleanField(
        "Request owner nutrition summary / ingredient review for this custom cake"
    )
    submit = SubmitField("Submit Custom Cake Request")


class NutritionRequestForm(FlaskForm):
    """Customer request form for missing nutrition details on a product."""

    requester_name = StringField(
        "Your Name",
        validators=[DataRequired(message="Please enter your name."), Length(min=2, max=120)],
    )
    requester_contact = StringField(
        "Phone or Email",
        validators=[
            DataRequired(message="Please enter a phone number or email so the bakery can reply."),
            Length(min=4, max=120),
        ],
    )
    notes = TextAreaField(
        "Specific Questions (Optional)",
        validators=[Optional(), Length(max=500)],
    )
    submit_nutrition_request = SubmitField("Request Nutrition Info")


class OrderTrackingForm(FlaskForm):
    """Order status tracking form with customer verification."""

    order_number = StringField(
        "Order Reference Number",
        validators=[
            DataRequired(message="Please enter your order reference (e.g. BF-20261201-XXXXXX)."),
            Length(min=6, max=32),
        ],
    )
    verification = StringField(
        "Phone Number or Email Used on Order",
        validators=[
            DataRequired(message="Please enter the phone number or email from your order."),
            Length(min=4, max=120),
        ],
    )
    submit = SubmitField("Track Order Status")
