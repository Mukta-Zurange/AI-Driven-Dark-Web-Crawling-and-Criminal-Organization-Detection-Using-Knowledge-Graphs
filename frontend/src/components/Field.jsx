import { useState } from "react";

export default function Field({ label, error, type = "text", ...props }) {
  const [show, setShow] = useState(false);
  const isPw = type === "password";
  const id = props.name;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="control">
        <input id={id} type={isPw && show ? "text" : type}
               aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-err` : undefined}
               {...props} />
        {isPw && (
          <button type="button" className="toggle" onClick={() => setShow(!show)}
                  aria-label={show ? "Hide password" : "Show password"}>
            {show ? "Hide" : "Show"}
          </button>
        )}
      </div>
      {error && <p className="err" id={`${id}-err`}>{error}</p>}
    </div>
  );
}
