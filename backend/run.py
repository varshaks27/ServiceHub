import os

from app import create_app, initialize_database


app = create_app()

# Keep explicit Flask CLI commands side-effect free; the web process initializes on startup.
if os.getenv("FLASK_RUN_FROM_CLI", "").strip().lower() != "true":
    initialize_database(app)


if __name__ == "__main__":
    app.run(port=5000)