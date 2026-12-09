import { useEffect, useState } from "react";
import { Award, BadgeCheck, ExternalLink, GraduationCap, ShieldCheck, Sparkles, Users } from "lucide-react";
import { api } from "../../lib/api";
import type { PageContent } from "../../lib/types";
import { useAuth } from "../../store/auth";
import { Card, LoadingBlock } from "../../components/ui";
import { HeroDecor } from "../../components/HeroDecor";

const HIGHLIGHTS = [
  {
    icon: <GraduationCap className="h-5 w-5" />,
    title: "20+ years of English teaching",
    text: "School syllabus, spoken English, professional workplace English and interview preparation — taught by a senior lecturer with over two decades of classroom experience.",
  },
  {
    icon: <Users className="h-5 w-5" />,
    title: "Small, focused classes",
    text: "Limited batch sizes so every learner gets speaking time, personal feedback and interview practice.",
  },
  {
    icon: <BadgeCheck className="h-5 w-5" />,
    title: "Government-registered institute",
    text: "Nexus Language and Psychology Academy (Private) Limited — registered under the Companies Act No. 07 of 2007, Reg. No. PV 00378862.",
  },
  {
    icon: <Award className="h-5 w-5" />,
    title: "Verifiable certificates",
    text: "Every completed programme ends with a QR-verified certificate that employers and institutions can check online.",
  },
];

export default function About() {
  const { settings } = useAuth();
  const [page, setPage] = useState<PageContent | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<PageContent>("/pages/about")
      .then(setPage)
      .catch(() => setPage(null))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingBlock />;

  const body = page?.body || settings?.about_body || "";

  return (
    <div className="relative overflow-hidden py-14">
      <HeroDecor variant="soft" />
      <div className="container-x relative">
        <div className="max-w-3xl">
          <p className="badge bg-primary/10 text-primary">About Us</p>
          <h1 className="mt-4 text-4xl font-extrabold tracking-tight">{page?.title || "About Us"}</h1>
          {page?.subtitle && <p className="mt-2 text-lg text-muted">{page.subtitle}</p>}
          <div className="mt-8 space-y-4 text-base leading-relaxed text-muted">
            {body.split("\n").filter(Boolean).map((para, i) => (
              <p key={i}>{para}</p>
            ))}
          </div>
        </div>

        {/* Managing Director & Senior Lecturer */}
        <section className="mt-14 grid items-center gap-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <div className="relative mx-auto w-full max-w-sm">
            <div className="absolute -inset-3 -z-10 rounded-[2rem] bg-gradient-to-br from-primary/25 via-transparent to-primary2/25 blur-2xl" />
            <img
              src="/team/upul-dasanayaka-2026.jpg"
              alt="Upul Dasanayaka — Managing Director and Senior English Lecturer"
              className="aspect-[4/5] w-full rounded-3xl border border-border object-cover shadow-soft"
              loading="lazy"
            />
            <div className="absolute inset-x-4 bottom-4 rounded-2xl bg-black/55 p-3 text-white backdrop-blur">
              <p className="font-bold">Upul Dasanayaka</p>
              <p className="text-xs text-white/85">Managing Director · Senior English Lecturer</p>
            </div>
          </div>

          <div>
            <span className="badge bg-primary/10 text-primary">
              <Sparkles className="h-3.5 w-3.5" /> Meet your lecturer
            </span>
            <h2 className="mt-4 text-2xl font-extrabold sm:text-3xl">
              Over 20 years of teaching English — classes led in person
            </h2>
            <p className="mt-3 text-muted">
              Every Nexus programme is conducted by <strong className="font-semibold text-ink">Upul Dasanayaka</strong>,
              Managing Director and Senior English Lecturer, who brings more than <strong className="font-semibold text-ink">20
              years of experience</strong> teaching English to school students, professionals and adults preparing for
              overseas employment.
            </p>
            <p className="mt-3 text-muted">
              His classes focus on real speaking confidence — school syllabus support, everyday workplace English, and
              preparation for the SLBFE English Proficiency Interview, with mock interviews and personal feedback.
            </p>
            <ul className="mt-6 space-y-2.5 text-sm">
              {[
                "School syllabus, spoken English and professional English",
                "SLBFE interview preparation with mock interviews",
                "Online via Zoom or in person at our centre",
                "Certificates verified online with a QR code",
              ].map((item) => (
                <li key={item} className="flex items-start gap-2.5">
                  <BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                  <span className="text-muted">{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* Director & Company Secretary */}
        <section className="mt-14 grid items-center gap-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
          <div className="relative mx-auto w-full max-w-sm">
            <div className="absolute -inset-3 -z-10 rounded-[2rem] bg-gradient-to-br from-primary/25 via-transparent to-primary2/25 blur-2xl" />
            <img
              src="/team/djb-amarathunge-2026.jpg"
              alt="Mrs. B.D.J.B. Amarathunge — Director & Company Secretary"
              className="aspect-[4/5] w-full rounded-3xl border border-border object-cover shadow-soft"
              loading="lazy"
            />
            <div className="absolute inset-x-4 bottom-4 rounded-2xl bg-black/55 p-3 text-white backdrop-blur">
              <p className="font-bold">Mrs. B.D.J.B. Amarathunge</p>
              <p className="text-xs text-white/85">
                Director &amp; Company Secretary · Attorney-at-Law · Psychological Counsellor
              </p>
            </div>
          </div>

          <div>
            <span className="badge bg-primary/10 text-primary">
              <ShieldCheck className="h-3.5 w-3.5" /> Leadership
            </span>
            <h2 className="mt-4 text-2xl font-extrabold sm:text-3xl">Director &amp; Company Secretary</h2>
            <p className="mt-3 text-muted">
              An Attorney-at-Law with over <strong className="font-semibold text-ink">15 years of legal experience</strong> and
              a qualified Psychological Counsellor, Mrs. B.D.J.B. Amarathunge brings a unique blend of legal acumen,
              strategic leadership, and empathetic guidance to Nexus Language and Psychology Academy (Pvt) Ltd.
            </p>
            <p className="mt-3 text-muted">
              As Director and Company Secretary, she oversees corporate governance, statutory compliance, and
              institutional administration while contributing valuable insight to the academy&apos;s psychology and
              student well-being initiatives.
            </p>
            <ul className="mt-6 space-y-2.5 text-sm">
              {[
                "Attorney-at-Law with over 15 years of legal experience",
                "Qualified Psychological Counsellor",
                "Corporate governance and statutory compliance",
                "Institutional administration and student well-being",
              ].map((item) => (
                <li key={item} className="flex items-start gap-2.5">
                  <BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                  <span className="text-muted">{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* What we offer */}
        <section className="mt-14 grid gap-5 sm:grid-cols-2">
          {HIGHLIGHTS.map((h) => (
            <Card key={h.title} className="p-6">
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                {h.icon}
              </span>
              <h3 className="mt-4 font-bold">{h.title}</h3>
              <p className="mt-1.5 text-sm text-muted">{h.text}</p>
            </Card>
          ))}
        </section>

        {/* Registered & certified */}
        <section className="mt-14">
          <Card className="grid items-center gap-8 p-6 lg:grid-cols-[1.1fr_1fr] lg:p-8">
            <div>
              <span className="badge bg-primary/10 text-primary">
                <ShieldCheck className="h-3.5 w-3.5" /> Registered &amp; certified
              </span>
              <h2 className="mt-4 text-2xl font-extrabold">A government-registered academy</h2>
              <p className="mt-3 text-muted">
                Nexus Language and Psychology Academy (Private) Limited is registered under the Companies Act No. 07 of
                2007, Sri Lanka — <strong className="font-semibold text-ink">Reg. No. PV 00378862</strong>. Our
                Certificate of Incorporation (Form 2A) issued by the Registrar of Companies is available to view.
              </p>
              <a
                href="/br-certificate.pdf"
                target="_blank"
                rel="noreferrer"
                className="btn-primary mt-5 inline-flex"
              >
                View business registration <ExternalLink className="h-4 w-4" />
              </a>
            </div>
            <a
              href="/br-certificate.pdf"
              target="_blank"
              rel="noreferrer"
              className="group relative block overflow-hidden rounded-2xl border border-border shadow-soft"
              title="Open the Registrar of Companies verification"
            >
              <img
                src="/br-certificate-header.png"
                alt="Certificate of Incorporation — Nexus Language and Psychology Academy (PV 00378862)"
                className="w-full object-cover transition group-hover:scale-[1.02]"
                loading="lazy"
              />
            </a>
          </Card>
        </section>

        {page?.sections?.length ? (
          <div className="mt-10 grid gap-5 sm:grid-cols-2">
            {page.sections.map((s, i) => (
              <div key={i} className="card p-5">
                <h3 className="font-bold">{s.heading}</h3>
                <p className="mt-2 text-sm text-muted">{s.text}</p>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

