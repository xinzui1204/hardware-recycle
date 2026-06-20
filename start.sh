#!/bin/bash
# Render.com 启动脚本
gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120
