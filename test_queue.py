
from queue import InquiryQueue

# Create a queue
inquiries = InquiryQueue()

# Check if queue is empty
print("Is queue empty?", inquiries.is_empty())

# Add three buyer inquiries
inquiries.enqueue("B101", "Juan", "juan@email.com")
inquiries.enqueue("B101", "Pedro", "pedro@email.com")
inquiries.enqueue("B101", "Ana", "ana@email.com")

print("\nFirst inquiry:", inquiries.peek().buyer_name)

# Process inquiries in FIFO order
print("\nPROCESSING INQUIRIES:")

while not inquiries.is_empty():
    buyer = inquiries.dequeue()

    print(buyer.buyer_name, "-", buyer.item_id)

# Check queue after processing
print("\nIs queue empty?", inquiries.is_empty())
