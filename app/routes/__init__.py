# Route modules attach their endpoints to the shared `main` blueprint on import.
# Split by feature area; add new modules here so they register with the app.
from app.routes import auth, events, availability, notifications, groups, themes, blackjack, misc
