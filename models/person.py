class Person:
    def __init__(self, person_id, full_name, date_of_birth, contact_number):
        self.__person_id = person_id
        self.__full_name = full_name
        self.__date_of_birth = date_of_birth
        self.__contact_number = contact_number

    def get_person_id(self):
        return self.__person_id

    def get_full_name(self):
        return self.__full_name

    def get_date_of_birth(self):
        return self.__date_of_birth

    def get_contact_number(self):
        return self.__contact_number