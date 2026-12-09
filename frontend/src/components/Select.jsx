import "../roles.css";

export default function Select({ label, name, options, hint, ...props }) {
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      <select id={name} name={name} {...props}>
        {options.map(([value, text]) => (
          <option key={value} value={value}>{text}</option>
        ))}
      </select>
      {hint && <p className="hint">{hint}</p>}
    </div>
  );
}