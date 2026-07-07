from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate


db = SQLAlchemy()
bcrypt = Bcrypt()
csrf = CSRFProtect()  # makes csrf_token() available in all templates
login_manager = LoginManager()
login_manager.login_view = "main.login_page"
# where @fresh_login_required sends users whose session was restored from the
# remember cookie — they re-enter their password before destructive actions
login_manager.refresh_view = "main.login_page"
limiter = Limiter(key_func=get_remote_address, default_limits=[])
migrate = Migrate()

def create_app(config=None):
    from app.config import Config
    if config is None:
        config = Config
    flask_app = Flask(__name__)
    flask_app.config.from_object(config)

    if not flask_app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY environment variable must be set")

    db.init_app(flask_app)
    bcrypt.init_app(flask_app)
    csrf.init_app(flask_app)
    login_manager.init_app(flask_app)
    limiter.init_app(flask_app)
    migrate.init_app(flask_app, db)

    from app.blueprints import main
    flask_app.register_blueprint(main)

    @flask_app.errorhandler(429)
    def too_many_requests(e):
        return jsonify(error="Too many requests. Please slow down and try again later."), 429

    return flask_app

from app import routes, models

@login_manager.user_loader
def load_user(user_id):
    return models.User.query.get(int(user_id))
