"""The landing page and README lead with the real-phone-call proof and the tech used, and claim only live languages."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "site" / "index.html").read_text()
README = (ROOT / "README.md").read_text()


def test_landing_shows_twilio_proof_banner_before_the_hero():
    assert 'class="call-proof"' in INDEX
    assert INDEX.index('class="call-proof"') < INDEX.index('class="hero-card"')
    banner = INDEX[INDEX.index('class="call-proof"'):INDEX.index('class="hero-card"')]
    assert "Twilio" in banner and "real phone calls" in banner and "/trust#checklist" in banner


def test_landing_lists_the_tech_stack():
    assert 'class="tech-stack"' in INDEX
    stack = INDEX[INDEX.index('class="tech-stack"'):]
    for name in ("Twilio", "ElevenLabs", "Sarvam", "Groq", "FastAPI", "Python", "Vercel", "Neon"):
        assert name in stack[:4000], name


def test_site_claims_only_live_languages():
    for page in ROOT.glob("site/*.html"):
        text = page.read_text()
        assert "23 languages" not in text and "speaks 12" not in text, page.name
    for page in ROOT.glob("frontend/*.html"):
        assert "Hears 23 languages" not in page.read_text(), page.name


def test_readme_top_has_call_proof_and_tech_badges():
    top = README[:README.index("## Try it in two minutes")]
    assert "Tested on real phone calls" in top and "Twilio" in top
    for logo in ("logo=twilio", "logo=python", "logo=fastapi", "logo=vercel", "logo=elevenlabs", "logo=postgresql"):
        assert logo in top, logo


def test_no_page_links_into_the_private_repository():
    """Judges cannot open it: every such link was a "page not found" for them."""
    pages = [*Path("site").glob("*.html"), *Path("frontend").glob("*.html")]
    assert pages and not [p.name for p in pages if "github.com/neevmodh" in p.read_text()]
