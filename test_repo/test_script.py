import sys


class ArrayReader:
    def __init__(self, arr):
        self.arr = arr

    def get(self, index: int) -> int:
        # If index is out of bounds, return 2^31 - 1
        if index >= len(self.arr):
            return 2147483647
        return self.arr[index]
    
class Solution:
    def search(self, reader: 'ArrayReader', target: int) -> int:
        
        left = 0
        right = 1
        
        while reader.get(right) < target:
            left = right
            right <<= 1
        
        
        mid = 0
        while left <= right:
            mid = left + (right - left) // 2
            num = reader.get(mid)
            
            if num == target:
                return mid
            elif num < target:
                left = mid + 1
            else:
                right = mid - 1
            
        return -1

# 3. Test Runner
def run_tests():
    test_cases = [
        {
            "name": "Standard Case (Target in middle)",
            "secret": [-1, 0, 3, 5, 9, 12],
            "target": 9,
            "expected": 4
        },
        {
            "name": "Target Not Found (Value missing within range)",
            "secret": [-1, 0, 3, 5, 9, 12],
            "target": 2,
            "expected": -1
        },
        {
            "name": "Target at Index 0",
            "secret": [-1, 0, 3, 5, 9, 12],
            "target": -1,
            "expected": 0
        },
        {
            "name": "Target at Last Index",
            "secret": [-1, 0, 3, 5, 9, 12],
            "target": 12,
            "expected": 5
        },
        {
            "name": "Target Larger than Max (Out of bounds check)",
            "secret": [-1, 0, 3, 5, 9, 12],
            "target": 15,
            "expected": -1
        },
        {
            "name": "Target Smaller than Min",
            "secret": [-1, 0, 3, 5, 9, 12],
            "target": -5,
            "expected": -1
        },
        {
            "name": "Single Element (Found)",
            "secret": [5],
            "target": 5,
            "expected": 0
        },
        {
            "name": "Single Element (Not Found)",
            "secret": [5],
            "target": 10,
            "expected": -1
        },
        {
            "name": "Large Array (Testing LogN performance)",
            "secret": list(range(0, 10000)), # [0, 1, 2, ... 9999]
            "target": 9999,
            "expected": 9999
        }
    ]

    sol = Solution()
    passed_count = 0

    print(f"{'TEST NAME':<45} | {'STATUS':<6} | {'RESULT'}")
    print("-" * 75)

    for case in test_cases:
        reader = ArrayReader(case["secret"])
        result = sol.search(reader, case["target"])
        
        status = "PASS" if result == case["expected"] else "FAIL"
        if status == "PASS": passed_count += 1
        
        print(f"{case['name']:<45} | {status:<6} | Expected: {case['expected']}, Got: {result}")

    print("-" * 75)
    print(f"Total: {passed_count}/{len(test_cases)} passed.")

if __name__ == "__main__":
    run_tests()
    print("All tests completed.")