const PORTFOLIO = "https://0vertrained.github.io";

function Outside({ href, className, children }: { href: string; className?: string; children: string }) {
  return (
    <a href={href} className={className} target="_blank" rel="noopener noreferrer">
      {children}<span className="visually-hidden"> (opens in a new tab)</span>
    </a>
  );
}

/** What Caduceus is and who built it, for someone who arrives at the demo knowing neither. It goes wherever the
 *  roster is the sign-in, so never in a health system's own deployment. The walkthrough opens in its own tab: the
 *  page moves on by itself when the server is up, and would take a player with it. */
export function AboutDemo() {
  return (
    <section className="about" aria-labelledby="about-caduceus">
      <h1 className="page-title" id="about-caduceus">An AI agent for insurance approvals</h1>
      <p className="lead">
        Before a clinic can book an MRI, the patient’s insurer has to approve it. Caduceus checks the chart against the
        insurer’s rules, shows the evidence for each one and drafts the request. A person approves everything it sends,
        and no outside model sees who the patient is.
      </p>
      <div className="about__links">
        <Outside href="/demo.mp4" className="btn btn--secondary">Watch the 2½-minute walkthrough</Outside>
        <Outside href={`${PORTFOLIO}/work/caduceus/`} className="btn btn--secondary">Read the case study</Outside>
      </div>
      <p className="support">
        Built by Rami, a software engineer who spent nearly five years on Epic referrals at a New Mexico hospital
        system. Referrals are where prior authorization begins. See his <Outside href={PORTFOLIO}>portfolio</Outside>,{" "}
        <Outside href="https://www.linkedin.com/in/rami-m-2931099b">LinkedIn</Outside> or{" "}
        <Outside href="https://github.com/0vertrained/Caduceus">the code</Outside>.
      </p>
    </section>
  );
}
