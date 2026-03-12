import os
import json
import signal
import subprocess
import threading
import time
from datetime import datetime
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

# Global state
process = None
process_lock = threading.Lock()
log_buffer = []
MAX_LOG_LINES = 500

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Results')
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')

os.makedirs(RESULTS_DIR, exist_ok=True)


def read_emails():
    """Read all registered emails from Results directory."""
    emails = []
    for fname in ['logged_email.txt', 'unlogged_email.txt']:
        fpath = os.path.join(RESULTS_DIR, fname)
        if os.path.exists(fpath):
            try:
                mtime = os.path.getmtime(fpath)
                with open(fpath, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        parts = line.split(': ', 1)
                        email = parts[0] if len(parts) >= 1 else line
                        password = parts[1] if len(parts) >= 2 else ''
                        emails.append({
                            'email': email,
                            'password': password,
                            'source': fname.replace('.txt', ''),
                            'time': datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M')
                        })
            except Exception as e:
                print(f"Error reading {fname}: {e}")

    # Also check token file
    token_path = os.path.join(RESULTS_DIR, 'outlook_token.txt')
    if os.path.exists(token_path):
        try:
            with open(token_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split('---')
                    email = parts[0] if len(parts) >= 1 else line
                    password = parts[1] if len(parts) >= 2 else ''
                    emails.append({
                        'email': email,
                        'password': password,
                        'source': 'oauth2_token',
                        'time': datetime.fromtimestamp(os.path.getmtime(token_path)).strftime('%Y-%m-%d %H:%M')
                    })
        except Exception as e:
            print(f"Error reading token file: {e}")

    return emails


def log_reader(proc):
    """Read process output and store in buffer."""
    global log_buffer
    try:
        for line in iter(proc.stdout.readline, ''):
            if line:
                timestamp = datetime.now().strftime('%H:%M:%S')
                entry = f"[{timestamp}] {line.rstrip()}"
                log_buffer.append(entry)
                if len(log_buffer) > MAX_LOG_LINES:
                    log_buffer = log_buffer[-MAX_LOG_LINES:]
    except:
        pass


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/emails')
def api_emails():
    return jsonify({'emails': read_emails()})


@app.route('/api/status')
def api_status():
    global process
    with process_lock:
        if process and process.poll() is None:
            status = 'running'
        else:
            status = 'stopped'
    return jsonify({'status': status})


@app.route('/api/logs')
def api_logs():
    since = request.args.get('since', 0, type=int)
    return jsonify({'logs': log_buffer[since:], 'total': len(log_buffer)})


@app.route('/api/start', methods=['POST'])
def api_start():
    global process, log_buffer
    with process_lock:
        if process and process.poll() is None:
            return jsonify({'error': '任务正在运行中'}), 400

        log_buffer = []
        try:
            env = os.environ.copy()
            env['DISPLAY'] = ':99'
            process = subprocess.Popen(
                ['python3', 'OutlookRegister_patchright.py'],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                cwd=os.path.dirname(os.path.abspath(__file__)),
                env=env
            )
            reader = threading.Thread(target=log_reader, args=(process,), daemon=True)
            reader.start()
            return jsonify({'message': '注册任务已启动'})
        except Exception as e:
            return jsonify({'error': str(e)}), 500


@app.route('/api/stop', methods=['POST'])
def api_stop():
    global process
    with process_lock:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except:
                process.kill()
            return jsonify({'message': '注册任务已停止'})
        return jsonify({'message': '没有正在运行的任务'})


@app.route('/api/config', methods=['GET'])
def api_get_config():
    try:
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            config = json.load(f)
        return jsonify(config)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/config', methods=['POST'])
def api_save_config():
    try:
        new_config = request.json
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(new_config, f, indent=4, ensure_ascii=False)
        return jsonify({'message': '配置已保存'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/clear', methods=['POST'])
def api_clear_emails():
    """Clear all registered email files."""
    try:
        for fname in ['logged_email.txt', 'unlogged_email.txt', 'outlook_token.txt']:
            fpath = os.path.join(RESULTS_DIR, fname)
            if os.path.exists(fpath):
                open(fpath, 'w').close()
        return jsonify({'message': '邮箱记录已清空'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=33333, debug=False)
