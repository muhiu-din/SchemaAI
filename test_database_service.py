from backend.services.database_service import (
    list_databases,
    get_database_path,
    validate_database_name
)


print("\nDATABASE SERVICE TEST\n")

# Test database name validation
print("Valid name:", validate_database_name("university"))

# Test path generation
print("Database path:", get_database_path("university"))

# Test database discovery
databases = list_databases()

print("\nAVAILABLE DATABASES:")

for database in databases:
    print(database)

print("\nTotal databases:", len(databases))

print("\nDATABASE SERVICE TEST PASSED")