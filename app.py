from flask import Flask, jsonify
from config import Config


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok", "service": "slotpulse"}), 200

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])