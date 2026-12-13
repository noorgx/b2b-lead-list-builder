from leadlist.extract import extract_page, pick_follow_links

HOME = """
<html><head><title>Acme Roasters | Specialty coffee</title>
<meta name="description" content="Coffee roastery and wholesale for cafes in Berlin."></head>
<body>
<a href="/kontakt">Kontakt</a> <a href="/team">Team</a> <a href="/blog/post-1">Blog</a>
<a href="https://other.example/contact">External</a> <a href="mailto:Info@acme.de?subject=Hi">Mail</a>
<a href="tel:+49 30 1234567">Call</a>
<a href="https://www.linkedin.com/company/acme-roasters">LinkedIn</a>
<p>Sales: sales [at] acme [dot] de or jane.doe@acme.de</p>
<script>var x = "tracking@analytics.example";</script>
<img src="logo@2x.png">
</body></html>
"""


def test_extracts_contacts_and_meta() -> None:
    f = extract_page(HOME, base_url="https://www.acme.de/", domain="acme.de")
    assert f.title == "Acme Roasters | Specialty coffee"
    assert f.description == "Coffee roastery and wholesale for cafes in Berlin."
    assert set(f.emails) == {"info@acme.de", "sales@acme.de", "jane.doe@acme.de"}
    assert f.phones == ("+49 30 1234567",)
    assert f.socials == ("https://www.linkedin.com/company/acme-roasters",)
    assert "coffee" in f.keywords


def test_ignores_script_text_and_image_names() -> None:
    f = extract_page(HOME, base_url="https://www.acme.de/", domain="acme.de")
    assert "tracking@analytics.example" not in f.emails
    assert not any(e.endswith(".png") for e in f.emails)


def test_follows_only_same_site_contact_like_links() -> None:
    links = pick_follow_links(HOME, base_url="https://www.acme.de/", domain="acme.de", limit=3)
    assert links == ["https://www.acme.de/kontakt", "https://www.acme.de/team"]
