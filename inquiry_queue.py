
class InquiryNode:
    def __init__(self, item_id, buyer_name, buyer_contact, buyer_email=None):
        self.item_id = item_id
        self.buyer_name = buyer_name
        self.buyer_contact = buyer_contact
        # CvSU email of the logged-in buyer (used for the notification email)
        self.buyer_email = buyer_email

        self.next = None

class InquiryQueue:
    def __init__(self):
        self.front = None
        self.rear = None

    def is_empty(self):
        return self.front is None


    def enqueue(self, item_id, buyer_name, buyer_contact, buyer_email=None):
        new_node = InquiryNode(item_id, buyer_name, buyer_contact, buyer_email)

        # If the queue is empty
        if self.is_empty():
            self.front = new_node
            self.rear = new_node

        else:
            self.rear.next = new_node
            self.rear = new_node


    def dequeue(self):

        # Check if the queue is empty
        if self.is_empty():
            return None

        removed_node = self.front

        # Move front to the next inquiry
        self.front = self.front.next

        # If the queue becomes empty
        if self.front is None:
            self.rear = None

        return removed_node


    def peek(self):
        if self.is_empty():
            return None

        return self.front
    

    def get_all(self):
        inquiries = []
        current = self.front

        while current is not None:
            inquiries.append(current)
            current = current.next

        return inquiries

    
