from inflation import *

# Example usage:
original_price = float(input("Enter original price: "))
years = int(input("Enter year start: "))
yeare = int(input("Enter year end: "))

converted_price = convert_price_based_on_inflation(original_price, years, yeare)
print(f"Converted price during start of year {yeare} : ₹{converted_price}")
