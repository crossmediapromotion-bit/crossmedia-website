# Iter 78: ensure TEST team member account exists (deleted with `--drop`)
import sys, uuid, bcrypt
from datetime import datetime, timezone
from pymongo import MongoClient
d = MongoClient("mongodb://localhost:27017")["crossmedia_db"]
E = "test_team@example.com"
if "--drop" in sys.argv:
    print(d.users.delete_many({"email": E, "name": "TEST Priya"}).deleted_count)
elif not d.users.find_one({"email": E}):
    d.users.insert_one({"id": str(uuid.uuid4()), "email": E, "email_norm": E, "name": "TEST Priya", "role": "admin", "admin_role": "team_member",
                        "verification_status": "verified", "auth_provider": "password", "created_at": datetime.now(timezone.utc).isoformat(),
                        "password_hash": bcrypt.hashpw(b"Team@12345", bcrypt.gensalt()).decode()})
    print("created")
print(d.users.count_documents({"email": "tdtest@example.com"}))
