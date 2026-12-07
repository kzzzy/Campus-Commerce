
from bst import BinarySearchTree

products = BinarySearchTree()

# Insert sample products
products.insert("B101", "Calculus Textbook", "Math book", 350, "Juan", "juan@email.com")
products.insert("S205", "Scientific Calculator", "Calculator", 450, "Pedro", "pedro@email.com")
products.insert("B115", "Engineering Set", "Drawing set", 200, "Ana", "ana@email.com")

# Display products before deletion
print("BEFORE DELETION:")

for product in products.inorder():
    print(product.item_id, "-", product.product_name)

# Delete a product
print("\nDeleting B115:", products.delete("B115"))

# Display products after deletion
print("\nAFTER DELETION:")

for product in products.inorder():
    print(product.item_id, "-", product.product_name)

# Try deleting a nonexistent product
print("\nDeleting Z999:", products.delete("Z999"))



