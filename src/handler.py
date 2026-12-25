# AWS Lambda entry point: translates API Gateway HTTP API events into
# ordinary WSGI requests for the Flask app, so app.py needs no Lambda code.
from apig_wsgi import make_lambda_handler

from app import app

handler = make_lambda_handler(app)
