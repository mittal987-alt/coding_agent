"""In-memory user repository used by examples."""


class UserRepository:
    def __init__(self, records):
        self.records = records

    def find_by_id(self, user_id: str):
        return self.records[user_id]

    def insert(self, record):
        self.records[record["email"]] = record
        return record
