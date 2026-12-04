import { KestrelMark } from "../components/Kestrel";
import { personas } from "../personas";

export function SignIn({ onSignIn, busy }: { onSignIn: (id: string) => void; busy: boolean }) {
  return (
    <div className="signin">
      <section className="signin__brand">
        <div className="signin__logo"><KestrelMark size={40} /><span>Kestrel Bank</span></div>
        <div>
          <h1>Operations portal</h1>
          <p>Customers, accounts and payments for Kestrel's US, EU and APAC books. What you can see and do is
            decided by policy at every request.</p>
        </div>
        <p className="signin__foot">Demo environment with synthetic customers. Sign-in by Amazon Cognito.</p>
      </section>
      <section className="signin__people" aria-labelledby="who">
        <h2 id="who">Sign in as</h2>
        <ul>
          {personas.map((p) => (
            <li key={p.id}>
              <button onClick={() => onSignIn(p.id)} disabled={busy}>
                <span className="avatar avatar--lg">{p.name[0]}</span>
                <span className="signin__person">
                  <strong>{p.name}</strong>
                  <span>{p.title}, {p.region}</span>
                  <small>{p.blurb}</small>
                </span>
                <code>{p.id}</code>
              </button>
            </li>
          ))}
        </ul>
        <p className="hint">You'll finish on the Cognito page. Passwords: <code>terraform output -json persona_passwords</code>.</p>
      </section>
    </div>
  );
}
