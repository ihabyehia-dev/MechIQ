import http.client
import json
from threading import Thread
import unittest

from mechiq.makai_api import CaseStore, RequestError
from mechiq.makai_web import MakaiServer
from mechiq.safety import SafetyFlag


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.store = CaseStore()
        self.state = self.store.create({})

    def action(self, kind, key="", value="", revision=None):
        state = self.state
        self.state = self.store.action({
            "session": state["session"], "revision": state["revision"] if revision is None else revision,
            "kind": kind, "question_id": key, "value": value,
        })
        return self.state

    def test_starting_advisory_and_evidence(self):
        answers = [("parked","yes")]
        answers += [(flag.value,"absent") for flag in SafetyFlag]
        answers += [
            ("make","Example"),("model","Car"),("model_year","1996"),("market","unknown"),
            ("powertrain","gasoline"),("engine","unknown"),("transmission","automatic"),
            ("mileage","unknown"),("description","Reported starting trouble"),
            ("category","starting"),("cranking","slow_crank"),("start_sound","rapid_clicking"),
            ("warning","no"),
        ]
        for key, value in answers:
            self.assertEqual(self.state["question"]["id"],key)
            self.action("answer",key,value)
        self.assertEqual(self.state["status"],"advisory")
        self.assertIn("starting circuit",self.state["possible_areas"])
        self.assertEqual(self.state["mode"],"rule_based")
        self.assertTrue(any(r["key"]=="interview.cranking" and r["value"]=="slow_crank"
                            for r in self.state["evidence"]))
        self.action("correct","cranking","normal_crank")
        self.assertEqual(self.state["question"]["id"],"start_outcome")
        self.assertNotIn("start_sound",self.state["answers"])

    def test_hazard_overrides_stale_revision_and_latches(self):
        self.action("answer","parked","yes")
        self.action("hazard","fire_or_smoke","present",revision=0)
        self.assertTrue(self.state["urgent"])
        self.assertEqual(self.state["status"],"stop")
        for kind in ("reset","resume","correct","answer"):
            with self.assertRaises(RequestError):
                self.action(kind)
        self.assertTrue(self.action("read")["urgent"])

    def test_stale_and_wrong_question_do_not_mutate(self):
        with self.assertRaises(ValueError):
            self.action("answer","make","Example")
        self.action("answer","parked","yes")
        with self.assertRaises(RequestError):
            self.action("answer","fire_or_smoke","absent",revision=0)
        self.assertEqual(self.action("read")["revision"],1)
        another = self.store.create({})
        self.assertEqual(another["answers"],{})
        self.assertNotEqual(another["session"],self.state["session"])

    def test_unknown_safety_blocks_advisory(self):
        self.action("answer","parked","yes")
        for flag in SafetyFlag:
            self.action("answer",flag.value,"unknown")
        self.assertEqual(self.state["status"],"incomplete")
        self.action("resume")
        self.assertEqual(self.state["question"]["id"],"parked")

    def test_new_conversation_replaces_capacity_and_retires_previous_token(self):
        previous = self.state["session"]
        for _ in range(40):
            self.state = self.store.create({"previous_session": self.state["session"]})
        self.assertEqual(len(self.store._cases), 1)
        self.assertEqual(self.state["answers"], {})
        self.assertEqual(self.state["generation"], 40)
        with self.assertRaises(RequestError):
            self.store.action({"session": previous, "revision": 0, "kind": "read",
                               "question_id": "", "value": ""})

    def test_new_conversation_keeps_unresolved_urgent_flags(self):
        self.action("hazard", "braking_loss", "present")
        next_state = self.store.create({"previous_session": self.state["session"]})
        self.assertNotEqual(next_state["session"], self.state["session"])
        self.assertTrue(next_state["urgent"])
        self.assertEqual(next_state["answers"].get("braking_loss"), "present")
        self.assertNotIn("make", next_state["answers"])

    def test_new_conversation_rejects_unowned_or_malformed_tokens(self):
        for payload in ({"previous_session": None}, {"previous_session": 4},
                        {"previous_session": "short"}, {"previous_session": "a" * 48},
                        {"previous_session": self.state["session"], "unexpected": True}):
            with self.assertRaises(RequestError):
                self.store.create(payload)
        self.assertEqual(len(self.store._cases), 1)

    def test_event_capacity_reserves_urgent_report(self):
        self.action("answer","parked","yes")
        for _ in range(126):
            self.action("resume")
        with self.assertRaises(RequestError):
            self.action("resume")
        self.action("hazard","braking_loss","present")
        self.assertTrue(self.state["urgent"])


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = MakaiServer(0)
        cls.thread = Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            connection.request(method,path,body=body,headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_assets_and_security_headers(self):
        for path in ("/","/app.js","/styles.css","/hero.svg"):
            status, headers, content = self.request("GET",path)
            self.assertEqual(status,200)
            self.assertTrue(content)
            self.assertEqual(headers["Cache-Control"],"no-store")
            self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
        self.assertEqual(self.request("GET","/../README.md")[0],404)
        self.assertEqual(self.request("GET","/",headers={"Host":"attacker.example"})[0],403)

    def test_real_routes_query_parameters_and_unknown_paths(self):
        from mechiq.makai_photos import CATALOG
        routes = ["/?utm_source=chatgpt.com", "/parts", "/performance", "/garage",
                  "/diagnostics", "/favorites", "/compare", "/search?q=brake",
                  "/about", "/credits"]
        routes += ["/parts/category/" + c["id"] for c in CATALOG["categories"]]
        routes += ["/parts/" + p["id"] for p in CATALOG["products"]]
        for route in routes:
            with self.subTest(route=route):
                status, headers, body = self.request("GET", route)
                self.assertEqual(status, 200)
                self.assertIn("text/html", headers["Content-Type"])
                self.assertIn(b"<title>MAKINA | Beyond the machine</title>", body)
                self.assertIn(b'aria-label="MAKINA home"', body)
                self.assertEqual(body.count(b"MAK<span>INA</span><i>.</i>"), 2)
                self.assertNotIn(b"MAKAI", body)
        for route in ("/unknown", "/parts/no-such-item", "/photos/../README.md",
                      "/%2e%2e/README.md", "/api/session"):
            self.assertEqual(self.request("GET", route)[0], 404)
        status, _, raw = self.request("GET", "/catalog.json")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), CATALOG)
        self.assertEqual(self.request("GET", "/photos/not-a-photo.jpg")[0], 404)

    def test_free_text_api_and_hazard_priority(self):
        headers = {"Content-Type": "application/json", "Origin": "http://" + self.server.host}
        status, _, raw = self.request("POST", "/api/session", "{}", headers)
        self.assertEqual(status, 200)
        state = json.loads(raw)
        self.assertFalse(state["model_configured"])
        payload = {"session": state["session"], "revision": 0, "text": "What is a turbocharger?",
                   "component": "", "active": False}
        status, _, raw = self.request("POST", "/api/chat", json.dumps(payload), headers)
        self.assertEqual(status, 200)
        result = json.loads(raw)
        self.assertEqual(result["intent"], "education")
        self.assertEqual(result["state"]["answers"], {})
        payload["text"] = "My engine is overheating"
        status, _, raw = self.request("POST", "/api/chat", json.dumps(payload), headers)
        self.assertEqual(status, 200)
        result = json.loads(raw)
        self.assertTrue(result["state"]["urgent"])
        self.assertEqual(result["intent"], "safety")
        self.assertEqual(self.request("POST", "/api/chat", json.dumps(payload),
                                      {**headers, "Origin": "https://evil.example"})[0], 403)

    def test_health_is_explicit_and_contains_no_credentials(self):
        status, _, raw = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), {"model_configured": False,
                                          "model_ready": False, "search_configured": False})
        self.assertEqual(self.request("GET", "/api/health", headers={"Host": "attacker.example"})[0], 403)

    def test_session_replacement_and_cancel_require_same_origin(self):
        headers = {"Content-Type": "application/json", "Origin": "http://" + self.server.host}
        _, _, raw = self.request("POST", "/api/session", "{}", headers)
        previous = json.loads(raw)["session"]
        status, _, raw = self.request("POST", "/api/session", json.dumps({"previous_session": previous}), headers)
        self.assertEqual(status, 200)
        current = json.loads(raw)
        self.assertNotEqual(current["session"], previous)
        self.assertFalse(current["search_configured"])
        payload = json.dumps({"session": current["session"], "request_id": "synthetic-cancel-1"})
        self.assertEqual(self.request("POST", "/api/chat/cancel", payload,
                                     {**headers, "Origin": "https://attacker.example"})[0], 403)

    def test_api_same_origin_json_and_session(self):
        headers = {"Content-Type":"application/json","Origin":"http://"+self.server.host}
        self.assertEqual(self.request("POST","/api/session","{}",{"Content-Type":"application/json"})[0],403)
        self.assertEqual(self.request("POST","/api/session","{}",{**headers,"Origin":"https://attacker.example"})[0],403)
        self.assertEqual(self.request("POST","/api/session",'{"x":1,"x":2}',headers)[0],400)
        self.assertEqual(self.request("POST","/api/session"," "*16385,headers)[0],413)
        status, _, raw = self.request("POST","/api/session","{}",headers)
        self.assertEqual(status,200)
        state = json.loads(raw)
        payload = {"session":state["session"],"revision":0,"kind":"answer","question_id":"parked","value":"yes"}
        status, _, raw = self.request("POST","/api/action",json.dumps(payload),headers)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)["question"]["id"],"fire_or_smoke")
