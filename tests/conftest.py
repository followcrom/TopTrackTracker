import os

import django

# Set before settings load: load_dotenv() won't override existing variables,
# so the tests never pick up production mode from a local .env.
os.environ["PLATFORM"] = "development"
os.environ.setdefault("SECRET_KEY", "test-only")
os.environ["DJANGO_SETTINGS_MODULE"] = "tttracker.settings"

django.setup()
