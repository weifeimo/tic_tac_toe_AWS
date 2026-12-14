import re

import psycopg2
from flask import Blueprint, current_app, jsonify, request

from db_check import get_connection
from passwords import hash_password

bp = Blueprint("auth_routes", __name__)


def validate_signup(name, password):
    errors = {}
    if len(name) < 2:
        errors["name"] = ["Name must be at least 2 characters long."]
    rules = [
        (len(password) >= 8, "Be at least 8 characters long"),
        (re.search(r"[a-zA-Z]", password), "Contain at least one letter."),
        (re.search(r"[0-9]", password), "Contain at least one number."),
        (re.search(r"[^a-zA-Z0-9]", password), "Contain at least one special character."),
    ]
    messages = [message for ok, message in rules if not ok]
    if messages:
        errors["password"] = messages
    return errors


def insert_user(username, password_hash):
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (username, password) VALUES (%s, %s) RETURNING id",
                    (username, password_hash),
                )
                return cur.fetchone()[0]
    finally:
        conn.close()


def read_credentials():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    name = data.get("name")
    password = data.get("password")
    return (
        name.strip() if isinstance(name, str) else "",
        password if isinstance(password, str) else "",
    )


@bp.route("/api/signup", methods=["POST"])
def signup():
    name, password = read_credentials()
    errors = validate_signup(name, password)
    if errors:
        return jsonify({"errors": errors}), 400
    try:
        insert_user(name, hash_password(password))
    except psycopg2.errors.UniqueViolation:
        return jsonify({"errors": {"name": ["This username is already taken."]}}), 409
    except psycopg2.Error:
        current_app.logger.exception("signup failed")
        return jsonify({"message": "Something went wrong. Please try again."}), 500
    return jsonify({"username": name}), 201