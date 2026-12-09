import unittest
from src.web_api import create_app

class ApiErrors(unittest.TestCase):
    def call(self, loader, query):
        status=[]
        body=b"".join(create_app(loader)({"PATH_INFO":"/api/offers","REQUEST_METHOD":"GET","QUERY_STRING":query},lambda s,h:status.append(s)))
        return status[0],body
    def test_duplicate(self):
        self.assertEqual(self.call(lambda:[],"q=a&q=b")[0],"400 Bad Request")
    def test_storage_error(self):
        def fail():
            raise ValueError("private")
        status,body=self.call(fail,"")
        self.assertEqual(status,"500 Internal Server Error")
        self.assertNotIn(b"private",body)
