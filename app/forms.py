from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Email, Length, EqualTo, Optional, ValidationError
import re


def _validate_password_strength(field):
    pw = field.data or ""
    if not re.search(r'[A-Z]', pw):
        raise ValidationError("Password must contain at least one capital letter.")
    if not re.search(r'[^A-Za-z0-9]', pw):
        raise ValidationError("Password must contain at least one special character.")


class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit   = SubmitField("Sign in")


class RegisterForm(FlaskForm):
    first_name       = StringField("First Name",       validators=[DataRequired()])
    last_name        = StringField("Last Name",        validators=[DataRequired()])
    email            = StringField("Email",            validators=[DataRequired(), Email()])
    username         = StringField("Username",         validators=[DataRequired(), Length(min=3, max=64)])
    password         = PasswordField("Password",       validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField("Confirm",        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")])
    submit           = SubmitField("Register")

    def validate_password(self, field):
        _validate_password_strength(field)


class GuestJoinForm(FlaskForm):
    display_name = StringField("Your name", validators=[DataRequired(), Length(min=1, max=64)])
    submit       = SubmitField("Join")


class UpgradeAccountForm(FlaskForm):
    username         = StringField("Username",   validators=[DataRequired(), Length(min=3, max=64)])
    email            = StringField("Email",      validators=[DataRequired(), Email()])
    password         = PasswordField("Password", validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField("Confirm",  validators=[DataRequired(), EqualTo("password", message="Passwords must match.")])
    submit           = SubmitField("Secure my account")

    def validate_password(self, field):
        _validate_password_strength(field)


class ProfileForm(FlaskForm):
    first_name   = StringField("First Name",   validators=[DataRequired()])
    last_name    = StringField("Last Name",    validators=[DataRequired()])
    email        = StringField("Email",        validators=[DataRequired(), Email()])
    phone_number = StringField("Phone",        validators=[Optional(), Length(max=20)])
    submit       = SubmitField("Save Changes")


class ForgotPasswordForm(FlaskForm):
    email  = StringField("Email", validators=[DataRequired(), Email()])
    submit = SubmitField("Send reset link")


class ResetPasswordForm(FlaskForm):
    password         = PasswordField("New Password",  validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField("Confirm",       validators=[DataRequired(), EqualTo("password", message="Passwords must match.")])
    submit           = SubmitField("Reset Password")

    def validate_password(self, field):
        _validate_password_strength(field)
