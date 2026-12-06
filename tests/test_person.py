from models.person import Person

# Create a fictional person
person1 = Person(
    "P001",
    "Jane Nambasa",
    "1990-05-15",
    "0700000000"
)

# Display the person's details
print("Person ID:", person1.get_person_id())
print("Full Name:", person1.get_full_name())
print("Date of Birth:", person1.get_date_of_birth())
print("Contact Number:", person1.get_contact_number())