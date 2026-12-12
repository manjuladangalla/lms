import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Award, BookOpen, BadgeCheck, CalendarClock, ChevronLeft, ChevronRight, HeartHandshake, Lock, Play, QrCode, Users, Sparkles, Video, X } from "lucide-react";
import { api, publicFileUrl } from "../../lib/api";
import { bannerTheme } from "../../lib/banners";
import { useRealtime } from "../../lib/realtime";
import { LearnFlowDecor } from "../../components/LearnFlowDecor";
import { Testimonials } from "../../components/Testimonials";
import RichText from "../../components/RichText";
import { effectiveEnrolMode } from "../../lib/enrol";
import type { Banner, CounsellingSlot, Programme } from "../../lib/types";
import { useAuth } from "../../store/auth";
import { Card, LoadingBlock } from "../../components/ui";

function ProgramCard({ p, onPreview }: { p: Programme; onPreview?: (p: Programme) => void }) {
  const { settings } = useAuth();
  const contactOnly = effectiveEnrolMode(p, settings) === "contact";
  return (
    <Link to={`/programmes/${p.slug}`} className="card group overflow-hidden transition hover:-translate-y-1 hover:shadow-soft">
      <div className="relative h-40 bg-gradient-to-br from-primary/80 via-primary2/70 to-accent/70">
        {p.cover_image_url && (
          <img src={publicFileUrl(p.cover_image_url)!} alt="" className="h-full w-full object-cover" />
        )}
        {p.intro_video_url && onPreview && (
          <button
            type="button"
            aria-label={`Play ${p.title} intro video`}
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              onPreview(p);
            }}
            className="absolute inset-0 grid place-items-center bg-black/25 transition hover:bg-black/40"
          >
            <span className="grid h-14 w-14 place-items-center rounded-full bg-black/55 text-white shadow-soft backdrop-blur transition group-hover:bg-primary">
              <Play className="ml-0.5 h-6 w-6" />
            </span>
          </button>
        )}
        <div className="absolute left-3 top-3 flex gap-2">
          <span className="badge bg-black/40 text-white backdrop-blur">
            {p.type === "class" ? "Class" : p.type === "course" ? "Course" : "Diploma"}
          </span>
          {!contactOnly && (p.is_free || p.price === 0) ? <span className="badge bg-success text-white">Free</span> : null}
        </div>
      </div>
      <div className="p-5">
        <div className="flex items-center gap-2 text-xs text-muted">
          {p.category && <span>{p.category}</span>}
          {p.level && <span>· {p.level}</span>}
          {p.duration && <span>· {p.duration}</span>}
        </div>
        <h3 className="mt-2 line-clamp-2 text-base font-bold group-hover:text-primary">{p.title}</h3>
        <RichText text={p.summary} maxChars={500} className="mt-1 text-sm leading-relaxed text-muted" />
        <div className="mt-4 flex items-center justify-between">
          {contactOnly ? (
            <span className="text-lg font-extrabold text-primary">Contact us</span>
          ) : (
            <span className="text-lg font-extrabold text-primary">
              {p.is_free || p.price === 0 ? "Free" : `${p.currency || "USD"} ${p.price}`}
            </span>
          )}
          <span className="inline-flex items-center gap-1 text-sm font-semibold text-primary">
            View <ArrowRight className="h-4 w-4 transition group-hover:translate-x-1" />
          </span>
        </div>
      </div>
    </Link>
  );
}

function HeroSlider({ banners }: { banners: Banner[] }) {
  const slides = banners.filter((b) => b.image_url);
  const [idx, setIdx] = useState(0);
  const paused = useRef(false);

  useEffect(() => {
    if (slides.length < 2) return;
    const t = setInterval(() => {
      if (paused.current) return;
      setIdx((i) => (i + 1) % slides.length);
    }, 6000);
    return () => clearInterval(t);
  }, [slides.length]);

  if (slides.length === 0) return null;
  const current = Math.min(idx, slides.length - 1);
  const go = (d: number) => setIdx((i) => (i + d + slides.length) % slides.length);

  return (
    <div
      className="absolute inset-0 bg-slate-900"
      onMouseEnter={() => (paused.current = true)}
      onMouseLeave={() => (paused.current = false)}
    >
      {slides.map((s, i) => (
        <img
          key={s.id}
          src={publicFileUrl(s.image_url!)!}
          alt=""
          aria-hidden="true"
          className={`absolute inset-0 h-full w-full object-cover transition-opacity duration-700 ${
            i === current ? "opacity-100" : "opacity-0"
          }`}
        />
      ))}
      <div className="absolute inset-0 bg-gradient-to-r from-black/75 via-black/55 to-black/25" />

      {slides.length > 1 && (
        <>
          <button
            aria-label="Previous slide"
            className="absolute left-4 top-1/2 z-10 hidden -translate-y-1/2 rounded-full bg-white/15 p-2.5 text-white backdrop-blur transition hover:bg-white/30 sm:block"
            onClick={() => go(-1)}
          >
            <ChevronLeft className="h-5 w-5" />
          </button>
          <button
            aria-label="Next slide"
            className="absolute right-4 top-1/2 z-10 hidden -translate-y-1/2 rounded-full bg-white/15 p-2.5 text-white backdrop-blur transition hover:bg-white/30 sm:block"
            onClick={() => go(1)}
          >
            <ChevronRight className="h-5 w-5" />
          </button>
          <div className="absolute bottom-6 left-1/2 z-10 flex -translate-x-1/2 gap-2">
            {slides.map((s, i) => (
              <button
                key={s.id}
                aria-label={`Slide ${i + 1}`}
                className={`h-2 rounded-full transition-all ${i === current ? "w-6 bg-white" : "w-2 bg-white/50"}`}
                onClick={() => setIdx(i)}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function BannerCarousel({ banners }: { banners: Banner[] }) {
  const [idx, setIdx] = useState(0);
  const paused = useRef(false);

  useEffect(() => {
    if (banners.length < 2) return;
    const t = setInterval(() => {
      if (paused.current) return;
      setIdx((i) => (i + 1) % banners.length);
    }, 5000);
    return () => clearInterval(t);
  }, [banners.length]);

  if (banners.length === 0) return null;
  const b = banners[Math.min(idx, banners.length - 1)];
  const theme = bannerTheme(b.theme);
  const go = (d: number) => setIdx((i) => (i + d + banners.length) % banners.length);

  return (
    <section
      className="container-x -mt-6"
      onMouseEnter={() => (paused.current = true)}
      onMouseLeave={() => (paused.current = false)}
    >
      <div
        className={`relative overflow-hidden rounded-3xl bg-gradient-to-r ${theme.className} p-8 text-white shadow-soft sm:p-12`}
      >
        <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-white/20 blur-3xl" />
        <div
          className={`relative min-h-[160px] items-center gap-6 sm:gap-8 ${
            b.side_image_url ? "grid sm:grid-cols-2" : "flex"
          }`}
        >
          {b.side_image_url && (
            <div className="overflow-hidden rounded-2xl shadow-lg">
              <img
                src={publicFileUrl(b.side_image_url)!}
                alt=""
                className="aspect-video w-full object-cover"
              />
            </div>
          )}
          <div className="relative flex min-w-0 flex-col justify-center">
            <span className="inline-flex w-fit items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-xs font-semibold backdrop-blur">
              <Sparkles className="h-3.5 w-3.5" /> Featured
            </span>
            <h2 className="mt-3 text-3xl font-extrabold sm:text-4xl">{b.title}</h2>
            {b.subtitle && <p className="mt-2 max-w-xl text-white/90">{b.subtitle}</p>}
            {b.cta_text && (
              <Link
                to={b.link_url || "/courses"}
                className="mt-5 inline-flex w-fit items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-bold text-slate-900 transition hover:-translate-y-0.5"
              >
                {b.cta_text} <ArrowRight className="h-4 w-4" />
              </Link>
            )}
          </div>
        </div>

        {banners.length > 1 && (
          <>
            <button
              aria-label="Previous banner"
              className="absolute left-3 top-1/2 hidden -translate-y-1/2 rounded-full bg-black/20 p-2 transition hover:bg-black/40 sm:block"
              onClick={() => go(-1)}
            >
              <ChevronLeft className="h-5 w-5" />
            </button>
            <button
              aria-label="Next banner"
              className="absolute right-3 top-1/2 hidden -translate-y-1/2 rounded-full bg-black/20 p-2 transition hover:bg-black/40 sm:block"
              onClick={() => go(1)}
            >
              <ChevronRight className="h-5 w-5" />
            </button>
            <div className="absolute bottom-4 left-1/2 flex -translate-x-1/2 gap-2">
              {banners.map((x, i) => (
                <button
                  key={x.id}
                  aria-label={`Banner ${i + 1}`}
                  className={`h-2 rounded-full transition-all ${i === idx ? "w-6 bg-white" : "w-2 bg-white/50"}`}
                  onClick={() => setIdx(i)}
                />
              ))}
            </div>
          </>
        )}
      </div>
    </section>
  );
}

export default function Home() {
  const { settings } = useAuth();
  const [programmes, setProgrammes] = useState<Programme[]>([]);
  const [banners, setBanners] = useState<Banner[]>([]);
  const [counselling, setCounselling] = useState<CounsellingSlot[]>([]);
  const [preview, setPreview] = useState<Programme | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const [p, b] = await Promise.all([
          api.get<{ items: Programme[] }>("/programmes?size=6"),
          api.get<Banner[]>("/banners").catch(() => []),
        ]);
        setProgrammes(p.items || []);
        setBanners(b || []);
      } finally {
        setLoading(false);
      }
    })();
    api
      .get<CounsellingSlot[]>("/counselling/upcoming-slots?limit=3")
      .then(setCounselling)
      .catch(() => setCounselling([]));
  }, []);

  useRealtime((event) => {
    if (event === "banners.changed") api.get<Banner[]>("/banners").then(setBanners).catch(() => {});
  });

  const heroSlider = banners.some((b) => b.image_url);

  return (
    <div>
      <section className="relative overflow-hidden border-b border-border bg-gradient-to-br from-slate-900 via-slate-900 to-slate-800 text-white">
        {heroSlider && <HeroSlider banners={banners} />}
        <LearnFlowDecor className={`hidden lg:block ${heroSlider ? "opacity-90" : ""}`} />
        <div className="container-x relative z-10 py-16 lg:py-28">
          <div className="max-w-3xl animate-fadeUp lg:max-w-[48%]">
            <span className="badge bg-white/15 text-white">
              <Sparkles className="h-3.5 w-3.5" /> {settings?.tagline || "Learn. Grow. Get Certified."}
            </span>
            <h1 className="mt-5 text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
              {settings?.home_hero_title || "Build Skills That Matter"}
            </h1>
            <p className="mt-5 max-w-2xl text-lg text-white/80">
              {settings?.home_hero_subtitle ||
                "Explore classes, courses and diploma programmes with expert lecturers and earn verified digital certificates."}
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/courses" className="btn-primary px-6 py-3 text-base">
                Browse Courses <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/memberships" className="btn-ghost px-6 py-3 text-base">
                View Memberships
              </Link>
            </div>
          </div>
        </div>
        <div className="relative z-0 h-72 overflow-hidden lg:hidden">
          <LearnFlowDecor className={heroSlider ? "opacity-80" : ""} />
        </div>
      </section>

      <BannerCarousel banners={banners} />

      <section className="container-x py-14">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { icon: <BookOpen className="h-5 w-5" />, label: "Programmes", value: programmes.length ? `${programmes.length}+` : "10+" },
            { icon: <Users className="h-5 w-5" />, label: "Active Learners", value: "500+" },
            { icon: <Award className="h-5 w-5" />, label: "Certificates Issued", value: "200+" },
            { icon: <BadgeCheck className="h-5 w-5" />, label: "QR Verified", value: "100%" },
          ].map((s) => (
            <Card key={s.label} className="flex items-center gap-4 p-5">
              <span className="rounded-xl bg-primary/10 p-3 text-primary">{s.icon}</span>
              <div>
                <p className="text-xl font-extrabold">{s.value}</p>
                <p className="text-sm text-muted">{s.label}</p>
              </div>
            </Card>
          ))}
        </div>
      </section>

      <section className="container-x pb-16">
        <div className="mb-8 flex items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-extrabold sm:text-3xl">Featured Programmes</h2>
            <p className="mt-1 text-muted">Classes, courses and diplomas to level up your career.</p>
          </div>
          <div className="hidden gap-2 sm:flex">
            <Link to="/classes" className="btn-ghost">Classes</Link>
            <Link to="/courses" className="btn-ghost">Courses</Link>
            <Link to="/diploma" className="btn-ghost">Diploma</Link>
          </div>
        </div>
        {loading ? (
          <LoadingBlock />
        ) : (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {programmes.map((p) => (
              <ProgramCard key={p.id} p={p} onPreview={setPreview} />
            ))}
          </div>
        )}
      </section>

      <Testimonials />

      <section className="border-y border-border bg-surface2/50 py-16">
        <div className="container-x grid items-center gap-10 lg:grid-cols-2">
          <div>
            <span className="badge bg-primary/10 text-primary">
              <Award className="h-3.5 w-3.5" /> Certification
            </span>
            <h2 className="mt-4 text-2xl font-extrabold sm:text-3xl">
              Finish with a certificate you can prove
            </h2>
            <p className="mt-3 text-muted">
              Every completed programme ends with an official certificate of completion from{" "}
              <strong className="font-semibold text-ink">
                Nexus Language and Psychology Academy (Private) Limited
              </strong>{" "}
              — a company registered in Sri Lanka under Reg. No. PV 00378862.
            </p>
            <ul className="mt-6 space-y-3 text-sm">
              <li className="flex items-start gap-2.5">
                <QrCode className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                <span>
                  <strong className="font-semibold">QR code on every certificate</strong> — employers can scan it and
                  confirm the holder, programme and issue date in seconds.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                <span>
                  <strong className="font-semibold">Public verification page</strong> — no login needed to check a
                  certificate number.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <Award className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                <span>
                  <strong className="font-semibold">Accepted documentation</strong> — suitable for SLBFE interviews,
                  employers and further study applications.
                </span>
              </li>
            </ul>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link to="/verify" className="btn-primary px-5 py-2.5">
                Verify a certificate <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/courses" className="btn-ghost px-5 py-2.5">
                Browse programmes
              </Link>
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-md">
            <div className="absolute -inset-3 -z-10 rounded-3xl bg-gradient-to-br from-primary/20 via-transparent to-primary2/20 blur-2xl" />
            <img
              src="/certificate-home-sample.jpg"
              alt="Sample Nexus Academy certificate of completion"
              className="w-full rounded-2xl border border-border shadow-soft"
              loading="lazy"
            />
            <span className="absolute right-4 top-4 rounded-full bg-black/55 px-3 py-1 text-[11px] font-semibold uppercase tracking-wide text-white backdrop-blur">
              Sample
            </span>
          </div>
        </div>
      </section>

      <section className="container-x mt-8 pb-16">
        <div className="grid gap-8 rounded-3xl border border-border bg-surface2/60 p-8 sm:p-10 lg:grid-cols-2 lg:items-center">
          <div>
            <span className="badge bg-primary/10 text-primary">
              <HeartHandshake className="h-3.5 w-3.5" /> Counselling
            </span>
            <h2 className="mt-4 text-2xl font-extrabold sm:text-3xl">
              Confidential support, when you need it
            </h2>
            <p className="mt-3 text-muted">
              Our qualified counsellors keep regular weekly slots, just like a clinic diary. Choose a counsellor, pick a
              day and a free time, and book online (Zoom) or in person at the centre - no account needed. What you
              discuss stays between you and your counsellor.
            </p>
            <ul className="mt-5 space-y-3 text-sm">
              <li className="flex items-start gap-2.5">
                <CalendarClock className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                <span>
                  <strong>Slots for every day of the week</strong> - mornings, afternoons and Saturdays. Once a time is
                  taken it disappears from the list.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <Video className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                <span>
                  <strong>Online or in person</strong> - Zoom meetings are created instantly for online bookings, with
                  the join link shown on your confirmation.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <Lock className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                <span>
                  <strong>Private by default</strong> - exam stress, anxiety, careers, relationships and big life
                  changes, for students, parents and adults.
                </span>
              </li>
            </ul>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link to="/counselling" className="btn-primary">
                Book a session <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/counselling" className="btn-ghost">
                Meet the counsellors
              </Link>
            </div>
          </div>

          <Card className="p-6">
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-bold">Next free slots</h3>
              <span className="badge bg-primary/10 text-primary">
                <CalendarClock className="h-3.5 w-3.5" /> This week
              </span>
            </div>
            {counselling.length === 0 ? (
              <p className="mt-4 text-sm text-muted">
                No free times right now - new slots are released weekly. Check the counselling page to see when the
                next ones open.
              </p>
            ) : (
              <ul className="mt-4 space-y-3">
                {counselling.map((slot) => (
                  <li key={`${slot.schedule_id}-${slot.start}`}>
                    <Link
                      to="/counselling"
                      className="flex items-center justify-between gap-3 rounded-xl border border-border bg-surface p-3 transition hover:border-primary"
                    >
                      <span>
                        <span className="block text-sm font-bold">
                          {new Date(slot.start).toLocaleString(undefined, {
                            weekday: "short",
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                        <span className="block text-xs text-muted">
                          {slot.counsellor_name} · {slot.mode === "in_person" ? "In person" : "Online"} ·{" "}
                          {slot.duration_min} min
                        </span>
                      </span>
                      <span className="text-sm font-semibold text-primary">Book</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-xs text-muted">
              Guest booking - your details are never shared with teachers or family.
            </p>
          </Card>
        </div>
      </section>

      <section className="container-x pb-16">
        <Card className="relative overflow-hidden p-8 sm:p-12">
          <div className="absolute inset-0 bg-gradient-to-r from-primary/10 to-accent/10" />
          <div className="relative flex flex-col items-start justify-between gap-6 sm:flex-row sm:items-center">
            <div>
              <h2 className="text-2xl font-extrabold">Earn a verified digital certificate</h2>
              <p className="mt-2 max-w-xl text-muted">
                Complete your programme and get a certificate with a unique QR code — verifiable by anyone, anywhere.
              </p>
            </div>
            <Link to="/verify" className="btn-primary whitespace-nowrap">
              Verify a Certificate
            </Link>
          </div>
        </Card>
      </section>

      {preview && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-black/75 p-4"
          onClick={() => setPreview(null)}
          role="presentation"
        >
          <div className="w-full max-w-3xl" onClick={(e) => e.stopPropagation()}>
            <div className="mb-3 flex items-center justify-between gap-3 text-white">
              <p className="truncate font-bold">{preview.title} — intro</p>
              <button
                type="button"
                aria-label="Close video"
                className="rounded-lg bg-white/15 p-2 transition hover:bg-white/30"
                onClick={() => setPreview(null)}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {(() => {
              const url = preview.intro_video_url!;
              const isYt = url.includes("youtube") || url.includes("youtu.be");
              return isYt ? (
                <iframe
                  className="aspect-video w-full rounded-2xl bg-black"
                  src={url.replace("watch?v=", "embed/").replace("youtu.be/", "youtu.be/embed/")}
                  title={`${preview.title} intro video`}
                  allowFullScreen
                />
              ) : (
                <video className="aspect-video w-full rounded-2xl bg-black" controls autoPlay src={publicFileUrl(url) || url} />
              );
            })()}
          </div>
        </div>
      )}
    </div>
  );
}
