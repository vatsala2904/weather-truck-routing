from django.test import SimpleTestCase, override_settings


class HealthTests(SimpleTestCase):
    @override_settings(REVISION="7fe3f2e")
    def test_reports_the_deployed_revision(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.json(), {"status": "ok", "revision": "7fe3f2e"})


class ErrorCodeTests(SimpleTestCase):
    def test_validation_errors_carry_the_input_code(self):
        response = self.client.post("/api/plan", {"load_lb": -5}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "input")
