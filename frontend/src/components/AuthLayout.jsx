import GraphArt from "./GraphArt.jsx";

export default function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <main className="auth">
      <aside className="auth-side">
        <p className="brand">Dark Web Investigator</p>
        <GraphArt />
        <div>
          <h2>Follow the shared identifiers.</h2>
          <p>Link crawled domains to the operators behind them, then review the organizations they form.</p>
        </div>
      </aside>
      <section className="auth-main">
        <div className="auth-card">
          <h1>{title}</h1>
          <p className="sub">{subtitle}</p>
          {children}
          <p className="switch">{footer}</p>
        </div>
      </section>
    </main>
  );
}
