class Solution:
    def singleNumber(self, nums: List[int]) -> int:
        dic = {}

        for num in nums:
            dic[num] = dic.get(num, 0) + 1

        for num in dic:
            if dic[num] == 1:
                return num
