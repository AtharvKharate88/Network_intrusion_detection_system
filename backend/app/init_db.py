from app.db.database import Base, initialize_database
from app.db import models  # Registers NetworkEvent with Base

initialize_database(Base)

print("NIDS database tables created successfully.")
