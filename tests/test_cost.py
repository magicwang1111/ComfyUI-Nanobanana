import unittest
from _loader import import_module
cost = import_module('py.api.cost')

class CostTests(unittest.TestCase):
    def test_usage_with_cache_and_modalities(self):
        item = cost.estimate_pro_cost({'usageMetadata': {'promptTokenCount':1000, 'cachedContentTokenCount':200, 'thoughtsTokenCount':100, 'candidatesTokensDetails':[{'modality':'IMAGE','tokenCount':1120},{'modality':'TEXT','tokenCount':50}]}},1,'4K')
        self.assertAlmostEqual(item['usd'], .13784)
        self.assertFalse(item['estimated_image'])
        self.assertFalse(item['partial'])

    def test_missing_usage_is_partial_image_estimate(self):
        item=cost.estimate_pro_cost({},2,'4K')
        self.assertAlmostEqual(item['usd'],.48)
        self.assertTrue(item['partial'])
        self.assertIn('部分费用',cost.format_cost_summary([item]))
        self.assertIn('未返回',cost.format_cost_summary([item]))

    def test_total_output_is_not_charged_as_image_tokens(self):
        item=cost.estimate_pro_cost({'usageMetadata':{'candidatesTokenCount':5000,'totalTokenCount':6000}},1,'1K')
        self.assertAlmostEqual(item['usd'],.1344)

    def test_parallel_cost_is_sum_of_requests(self):
        items=[cost.estimate_pro_cost({},1,'2K') for _ in range(3)]
        self.assertIn('$0.403200',cost.format_cost_summary(items))

    def test_invalid_usage_does_not_break_generation(self):
        item=cost.estimate_pro_cost({'usageMetadata':{'promptTokenCount':'bad','candidatesTokensDetails':None}},1,'1K')
        self.assertTrue(item['partial'])
