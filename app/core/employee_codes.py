def office_employee_prefix(name: str) -> str:
    return "".join(char for char in name.upper() if char.isalpha())[:3]
