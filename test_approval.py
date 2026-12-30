import unittest

from approval import is_approval


class IsApprovalTest(unittest.TestCase):
    def test_approve(self):
        for text in ['승인', '승인!', '승인.', '승인!!', '승인~', ' 승인 ',
                     '승인 해줘', '네 승인합니다', '네, 승인합니다.']:
            with self.subTest(text=text):
                self.assertTrue(is_approval(text))

    def test_reject(self):
        for text in ['승인하지 마', '승인 안 함', '승인 안 해', '승인하지 않을게',
                     '승인 취소', '승인 거절', '안 승인', '거절', '', '!!']:
            with self.subTest(text=text):
                self.assertFalse(is_approval(text))


if __name__ == '__main__':
    unittest.main()
