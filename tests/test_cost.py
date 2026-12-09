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

    def test_nb3_cache_and_thinking_are_not_double_charged(self):
        response = {'usageMetadata': {'promptTokenCount':1000, 'cachedContentTokenCount':200, 'thoughtsTokenCount':100,
                    'candidatesTokensDetails':[{'modality':'IMAGE','tokenCount':1120},{'modality':'TEXT','tokenCount':50}]}}
        item = cost.estimate_nano_banana_3_cost(response)
        self.assertAlmostEqual(item['usd'], .035955)
        self.assertFalse(item['partial'])

    def test_nb3_image_only_response_infers_zero_text(self):
        response = {'usageMetadata': {'promptTokenCount':1140, 'candidatesTokenCount':1120, 'thoughtsTokenCount':743,
                    'candidatesTokensDetails':[{'modality':'IMAGE','tokenCount':1120}]}}
        item = cost.estimate_nano_banana_3_cost(response)
        self.assertEqual(item['text'], 0)
        self.assertAlmostEqual(item['usd'], .0408825)
        self.assertFalse(item['partial'])

    def test_nb3_missing_usage_is_not_reported_as_free(self):
        item = cost.estimate_nano_banana_3_cost({})
        self.assertTrue(item['partial'])
        self.assertIn('无法估算', cost.format_cost_summary([item]))

    def test_nb3_total_without_image_breakdown_stays_partial(self):
        item = cost.estimate_nano_banana_3_cost({'usageMetadata': {'promptTokenCount':1000, 'candidatesTokenCount':5000, 'totalTokenCount':7000}})
        self.assertIsNone(item['image'])
        self.assertIsNone(item['text'])
        self.assertAlmostEqual(item['usd'], .0015)
        self.assertTrue(item['partial'])

    def test_nb3_snake_case_layers_and_output_remainder(self):
        item = cost.estimate_nano_banana_3_cost({'usage_metadata': {'prompt_token_count':1000, 'candidates_token_count':3410,
                    'thoughts_token_count':0, 'candidates_tokens_details':[{'modality':'IMAGE','token_count':3360}]}})
        self.assertEqual(item['text'], 50)
        self.assertAlmostEqual(item['usd'], .102675)

    def test_nb3_invalid_cache_leaves_input_cost_unknown(self):
        item = cost.estimate_nano_banana_3_cost({'usageMetadata': {'promptTokenCount':1000, 'cachedContentTokenCount':'invalid'}})
        self.assertTrue(item['partial'])
        self.assertEqual(item['usd'], 0)
