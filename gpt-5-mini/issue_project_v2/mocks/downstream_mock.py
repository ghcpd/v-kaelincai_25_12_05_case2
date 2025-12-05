from flask import Flask, request, jsonify
import time

app = Flask(__name__)

@app.route('/downstream/notify', methods=['POST'])
def notify():
    body = request.get_json(force=True)
    mode = body.get('mode', 'ok')
    if mode == 'delayed':
        time.sleep(2)
    if mode == 'fail':
        return jsonify({'error': 'downstream failure'}), 500
    return jsonify({'status': 'notified'})

if __name__ == '__main__':
    app.run(port=9090)
