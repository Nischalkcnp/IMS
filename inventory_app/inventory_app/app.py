import os
from flask import Flask, render_template, redirect, url_for, request, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import pandas as pd
import io

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-in-production")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///instance/inventory.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Ensure instance folder exists
os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


# ----------- MODELS -----------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    quantity = db.Column(db.Integer, default=0)
    price = db.Column(db.Float, default=0.0)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ----------- ROUTES -----------
@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    q = request.args.get("q", "").strip().lower()
    items = Item.query.all()
    if q:
        items = [i for i in items if q in i.name.lower()]
    low_threshold = 5
    return render_template("dashboard.html", items=items, q=q, low_threshold=low_threshold)


@app.route("/add_item", methods=["POST"])
@login_required
def add_item():
    name = request.form["name"].strip()
    quantity = int(request.form.get("quantity", 0))
    price = float(request.form.get("price", 0.0))
    if not name:
        flash("Name is required", "warning")
        return redirect(url_for("dashboard"))
    item = Item(name=name, quantity=quantity, price=price)
    db.session.add(item)
    db.session.commit()
    flash("Item added", "success")
    return redirect(url_for("dashboard"))


@app.route("/update_item/<int:item_id>", methods=["POST"])
@login_required
def update_item(item_id):
    item = Item.query.get_or_404(item_id)
    item.name = request.form["name"].strip()
    item.quantity = int(request.form.get("quantity", item.quantity))
    item.price = float(request.form.get("price", item.price))
    db.session.commit()
    flash("Item updated", "success")
    return redirect(url_for("dashboard"))


@app.route("/stock_in/<int:item_id>", methods=["POST"])
@login_required
def stock_in(item_id):
    item = Item.query.get_or_404(item_id)
    amount = int(request.form.get("amount", 0))
    if amount <= 0:
        flash("Enter a positive quantity", "warning")
    else:
        item.quantity += amount
        db.session.commit()
        flash(f"Added {amount} to {item.name}", "success")
    return redirect(url_for("dashboard"))


@app.route("/stock_out/<int:item_id>", methods=["POST"])
@login_required
def stock_out(item_id):
    item = Item.query.get_or_404(item_id)
    amount = int(request.form.get("amount", 0))
    if amount <= 0:
        flash("Enter a positive quantity", "warning")
    elif amount > item.quantity:
        flash("Not enough stock", "danger")
    else:
        item.quantity -= amount
        db.session.commit()
        flash(f"Removed {amount} from {item.name}", "success")
    return redirect(url_for("dashboard"))


@app.route("/delete_item/<int:item_id>", methods=["POST"])
@login_required
def delete_item(item_id):
    item = Item.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash("Item deleted", "info")
    return redirect(url_for("dashboard"))


@app.route("/export_csv")
@login_required
def export_csv():
    items = Item.query.all()
    df = pd.DataFrame([(i.id, i.name, i.quantity, i.price) for i in items], columns=["ID", "Name", "Quantity", "Price"])
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)
    return send_file(io.BytesIO(buf.getvalue().encode()), mimetype="text/csv", as_attachment=True, download_name="inventory_report.csv")


def bootstrap():
    """Create DB and default admin on first run."""
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username="admin").first():
            admin = User(username="admin")
            admin.set_password("admin")
            db.session.add(admin)
            db.session.commit()
            print("Created default user: admin / admin")


if __name__ == "__main__":
    bootstrap()
    app.run(host="0.0.0.0", port=5000, debug=True)
