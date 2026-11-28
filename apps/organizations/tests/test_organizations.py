from rest_framework.test import APITestCase

from apps.core.testing import make_bookable_org, make_user
from apps.organizations.models import Category, Organization


class PublicDiscoveryTests(APITestCase):
    def test_unpublished_organizations_are_hidden(self):
        data = make_bookable_org(is_published=False)
        self.assertEqual(self.client.get("/api/v1/organizations/").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/v1/organizations/{data.org.pk}/").status_code, 404)

    def test_published_organization_is_listed_with_starting_price(self):
        make_bookable_org()
        r = self.client.get("/api/v1/organizations/")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(str(r.data["results"][0]["starting_price"]), "20000.00")

    def test_detail_includes_services_and_workers_but_hides_inactive(self):
        data = make_bookable_org()
        data.worker.is_active = False
        data.worker.save()
        r = self.client.get(f"/api/v1/organizations/{data.org.pk}/")
        self.assertEqual(len(r.data["services"]), 1)
        self.assertEqual(len(r.data["workers"]), 0)

    def test_filter_by_category_and_city(self):
        data = make_bookable_org()
        cat = Category.objects.create(name="Beauty")
        data.org.category = cat
        data.org.save()
        self.assertEqual(self.client.get("/api/v1/organizations/?category=beauty").data["count"], 1)
        self.assertEqual(self.client.get("/api/v1/organizations/?category=health").data["count"], 0)
        self.assertEqual(self.client.get("/api/v1/organizations/?city=lagos").data["count"], 1)
        self.assertEqual(self.client.get("/api/v1/organizations/?city=abuja").data["count"], 0)

    def test_search_by_service_name(self):
        make_bookable_org()
        self.assertEqual(self.client.get("/api/v1/organizations/?search=braiding").data["count"], 1)
        self.assertEqual(self.client.get("/api/v1/organizations/?search=massage").data["count"], 0)

    def test_service_workers_endpoint_lists_eligible_workers(self):
        data = make_bookable_org()
        r = self.client.get(f"/api/v1/services/{data.service.pk}/workers/")
        self.assertEqual([w["name"] for w in r.data], ["Sarah Johnson"])


class ManagerScopingTests(APITestCase):
    def test_customer_cannot_use_manager_endpoints(self):
        self.client.force_authenticate(make_user("c@example.com", "customer"))
        self.assertEqual(self.client.get("/api/v1/manage/organizations/").status_code, 403)

    def test_manager_creates_organization_unpublished(self):
        manager = make_user("m@example.com", "org_manager")
        self.client.force_authenticate(manager)
        r = self.client.post("/api/v1/manage/organizations/", {"name": "Prime Clinic", "city": "Lagos"}, format="json")
        self.assertEqual(r.status_code, 201)
        org = Organization.objects.get(pk=r.data["id"])
        self.assertEqual(org.owner, manager)
        self.assertFalse(org.is_published)
        self.assertEqual(org.slug, "prime-clinic")

    def test_manager_cannot_publish_flag_via_update(self):
        manager = make_user("m@example.com", "org_manager")
        org = Organization.objects.create(owner=manager, name="X")
        self.client.force_authenticate(manager)
        self.client.patch(f"/api/v1/manage/organizations/{org.pk}/", {"is_published": True, "verification_status": "verified"}, format="json")
        org.refresh_from_db()
        self.assertFalse(org.is_published)
        self.assertEqual(org.verification_status, "unverified")

    def test_manager_cannot_see_or_edit_another_managers_organization(self):
        data = make_bookable_org()
        other = make_user("other@example.com", "org_manager")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get("/api/v1/manage/organizations/").data["count"], 0)
        self.assertEqual(self.client.patch(f"/api/v1/manage/organizations/{data.org.pk}/", {"name": "Hacked"}, format="json").status_code, 404)

    def test_manager_cannot_attach_service_to_someone_elses_organization(self):
        data = make_bookable_org()
        other = make_user("other@example.com", "org_manager")
        self.client.force_authenticate(other)
        r = self.client.post("/api/v1/manage/services/", {"organization": data.org.pk, "name": "Spy", "price": "1", "duration_minutes": 30}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_publish_requires_complete_setup(self):
        manager = make_user("m@example.com", "org_manager")
        org = Organization.objects.create(owner=manager, name="Empty Salon")
        self.client.force_authenticate(manager)
        r = self.client.post(f"/api/v1/manage/organizations/{org.pk}/publish/")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["error"]["code"], "not_ready")
        self.assertGreaterEqual(len(r.data["error"]["details"]["problems"]), 3)

    def test_complete_organization_can_be_published_and_unpublished(self):
        data = make_bookable_org(is_published=False)
        self.client.force_authenticate(data.owner)
        self.assertEqual(self.client.post(f"/api/v1/manage/organizations/{data.org.pk}/publish/").status_code, 200)
        data.org.refresh_from_db()
        self.assertTrue(data.org.is_published)
        self.client.post(f"/api/v1/manage/organizations/{data.org.pk}/unpublish/")
        data.org.refresh_from_db()
        self.assertFalse(data.org.is_published)

    def test_worker_schedule_break_must_fit_inside_shift(self):
        data = make_bookable_org()
        self.client.force_authenticate(data.owner)
        r = self.client.post("/api/v1/manage/schedules/", {"worker": data.worker.pk, "weekday": 0, "start_time": "09:00", "end_time": "12:00",
                                                          "break_start": "13:00", "break_end": "14:00"}, format="json")
        self.assertEqual(r.status_code, 400)
