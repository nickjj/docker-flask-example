import json
from pathlib import Path

from celery import Celery, Task
from flask import Flask, url_for
from werkzeug.debug import DebuggedApplication
from werkzeug.middleware.proxy_fix import ProxyFix

from hello.extensions import db, debug_toolbar
from hello.page.views import page
from hello.up.views import up


def create_celery_app(app=None):
    """
    Create a new Celery app and tie together the Celery config to the app's
    config. Wrap all tasks in the context of the application.

    :param app: Flask app
    :return: Celery app
    """
    app = app or create_app()

    class FlaskTask(Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery = Celery(app.import_name, task_cls=FlaskTask)
    celery.conf.update(app.config.get("CELERY_CONFIG", {}))
    celery.set_default()
    app.extensions["celery"] = celery

    return celery


def create_app(settings_override=None):
    """
    Create a Flask application using the app factory pattern.

    :param settings_override: Override settings
    :return: Flask app
    """
    app = Flask(__name__, static_folder="../public", static_url_path="")

    app.config.from_object("config.settings")

    if settings_override:
        app.config.update(settings_override)

    middleware(app)

    app.register_blueprint(up)
    app.register_blueprint(page)

    extensions(app)
    template_processors(app)

    return app


def extensions(app):
    """
    Register 0 or more extensions (mutates the app passed in).

    :param app: Flask application instance
    :return: None
    """
    debug_toolbar.init_app(app)
    db.init_app(app)


def middleware(app):
    """
    Register 0 or more middleware (mutates the app passed in).

    :param app: Flask application instance
    :return: None
    """
    # Enable the Flask interactive debugger in the browser for development.
    if app.debug:
        app.wsgi_app = DebuggedApplication(app.wsgi_app, evalex=True)

    # Set the real IP address into request.remote_addr when behind a proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app)


def template_processors(app):
    """
    Register 0 or more custom template processors (mutates the app passed in).

    :param app: Flask application instance
    :return: None
    """
    register_static_url_for(app)


def register_static_url_for(app):
    if not app.static_folder:
        return

    asset_url = app.config.get("APP_ASSET_URL", "").rstrip("/")
    manifest = {}

    # Allow the manifest to not exist which is common in development.
    try:
        manifest_path = Path(app.static_folder) / ".manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass

    def static_url_for(endpoint, **values):
        filename = values["filename"].lstrip("/")

        # Look up the filename and return the digested name if it exists,
        # otherwise fall back to the original filename.
        values["filename"] = manifest.get(filename, filename)

        url = url_for(endpoint, **values)

        return f"{asset_url}/{url.lstrip('/')}" if asset_url else url

    app.add_template_global(static_url_for)


celery_app = create_celery_app()
