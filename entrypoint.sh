#!/bin/bash
# Start Xvfb virtual display
Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp &
export DISPLAY=:99

# Wait for Xvfb to start
sleep 2

# Start the Flask web app
exec python3 app.py
