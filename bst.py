
from inquiry_queue import InquiryQueue


class Node:
    def __init__(self, item_id, product_name, description, price,
                 seller_name, seller_contact, image_filename=None,
                 seller_email=None):

        self.item_id = item_id
        self.product_name = product_name
        self.description = description
        self.price = price
        self.seller_name = seller_name
        self.seller_contact = seller_contact
        self.image_filename = image_filename
        # CvSU email of the account that owns this listing (None = legacy listing)
        self.seller_email = seller_email

        self.status = "Available"

        self.left = None
        self.right = None
        self.inquiries = InquiryQueue()


class BinarySearchTree:
    def __init__(self):
        self.root = None

    def insert(self, item_id, product_name, description, price,
               seller_name, seller_contact, image_filename=None,
               seller_email=None):

        new_node = Node(
            item_id,
            product_name,
            description,
            price,
            seller_name,
            seller_contact,
            image_filename,
            seller_email
        )

        if self.root is None:
            self.root = new_node
            return True

        current = self.root

        while True:
            if item_id == current.item_id:
                return False

            elif item_id < current.item_id:
                if current.left is None:
                    current.left = new_node
                    return True
                current = current.left

            else:
                if current.right is None:
                    current.right = new_node
                    return True
                current = current.right

    def search(self, item_id):
        current = self.root

        while current is not None:
            if item_id == current.item_id:
                return current

            elif item_id < current.item_id:
                current = current.left

            else:
                current = current.right

        return None

    def inorder(self):
        products = []
        self._inorder_helper(self.root, products)
        return products

    def _inorder_helper(self, current, products):
        if current is not None:
            self._inorder_helper(current.left, products)
            products.append(current)
            self._inorder_helper(current.right, products)

    def delete(self, item_id):
        self.root, deleted = self._delete_helper(
            self.root, item_id
        )
        return deleted

    def _delete_helper(self, current, item_id):

        if current is None:
            return current, False

        if item_id < current.item_id:
            current.left, deleted = self._delete_helper(
                current.left, item_id
            )

        elif item_id > current.item_id:
            current.right, deleted = self._delete_helper(
                current.right, item_id
            )

        else:
            deleted = True

            # Case 1: No child
            if current.left is None and current.right is None:
                return None, deleted

            # Case 2: One child
            elif current.left is None:
                return current.right, deleted

            elif current.right is None:
                return current.left, deleted

            # Case 3: Two children
            successor = current.right

            while successor.left is not None:
                successor = successor.left

            current.item_id = successor.item_id
            current.product_name = successor.product_name
            current.description = successor.description
            current.price = successor.price
            current.seller_name = successor.seller_name
            current.seller_contact = successor.seller_contact
            current.image_filename = successor.image_filename
            current.seller_email = successor.seller_email
            current.status = successor.status
            current.inquiries = successor.inquiries

            current.right, _ = self._delete_helper(
                current.right, successor.item_id
            )

        return current, deleted
