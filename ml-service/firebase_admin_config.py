
import os
import logging

import firebase_admin
from firebase_admin import credentials, firestore, auth

def initialize_firebase():
    """Initialize Firebase Admin SDK once."""

    try:
        return firebase_admin.get_app()
    except ValueError:
        # No default app exists. An unrelated named app may already be present.
        pass

    # Render secret files can be mounted at any path and configured using the
    # standard GOOGLE_APPLICATION_CREDENTIALS variable. ADC also supports the
    # runtime's attached service identity when no key file is needed.
    credential_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if credential_path:
        if not os.path.isfile(credential_path):
            raise RuntimeError("Configured Firebase credential file is unavailable.")
        certificate = credentials.Certificate(credential_path)
        app = firebase_admin.initialize_app(certificate)
    else:
        app = firebase_admin.initialize_app()

    logging.getLogger("askly-ai").info("Firebase Admin initialized")

    return app

def get_firebase_app():
    """Initialize only when an authenticated request needs Firebase."""
    return initialize_firebase()


class FirebaseAuthProxy:
    def verify_id_token(self, token):
        return auth.verify_id_token(token, app=get_firebase_app())


class FirestoreProxy:
    def collection(self, name):
        return firestore.client(app=get_firebase_app()).collection(name)


# Lazy clients keep imports and mocked API tests independent of real credentials.
firebase_auth = FirebaseAuthProxy()
firestore_db = FirestoreProxy()
