import json
import logging
from flask import Flask, request, jsonify
from .service import create_appointment, get_appointment, run_outbox_processor
import threading

app = Flask(__name__)

# structured logging
logger = logging.getLogger("appointment_service")
handler = logging.StreamHandler()
formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.INFO)

# start outbox processor thread
stop_event = threading.Event()
outbox_thread = threading.Thread(target=run_outbox_processor, args=(stop_event,), daemon=True)
outbox_thread.start()


@app.route("/v2/appointments", methods=["POST"])
def create_appt():
    body = request.get_json(force=True)
    user_id = body.get("user_id")
    when_ts = body.get("when_ts")
    idemp = request.headers.get("Idempotency-Key")
    req_id = request.headers.get("X-Request-Id")
    logger.info(json.dumps({"event": "create_request", "request_id": req_id, "user_id": user_id}))
    resp = create_appointment(user_id, when_ts, idemp)
    logger.info(json.dumps({"event": "create_response", "request_id": req_id, "result": resp}))
    return jsonify(resp), 201


@app.route("/v2/appointments/<appt_id>", methods=["GET"])
def get_appt(appt_id):
    req_id = request.headers.get("X-Request-Id")
    logger.info(json.dumps({"event": "get_request", "request_id": req_id, "appointment_id": appt_id}))
    appt = get_appointment(appt_id)
    if not appt:
        return jsonify({"error": "not found"}), 404
    return jsonify(appt)


def shutdown():
    stop_event.set()

if __name__ == '__main__':
    try:
        app.run(port=8081)
    finally:
        shutdown()
