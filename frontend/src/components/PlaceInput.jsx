import { useEffect, useId, useRef, useState } from 'react';
import { searchPlaces } from '../api';

/**
 * Text box with place suggestions. `value` is {label, lat, lon}; lat/lon are
 * null while the user is typing and get filled in when a suggestion is picked.
 * Plain text is still accepted, the server geocodes it on submit.
 */
export default function PlaceInput({ label, value, onChange, placeholder }) {
  const [suggestions, setSuggestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const listId = useId();
  const picked = value.lat != null;
  const query = value.label;
  const abortRef = useRef(null);

  useEffect(() => {
    if (picked || query.trim().length < 3) {
      setSuggestions([]);
      return undefined;
    }
    const timer = setTimeout(() => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      searchPlaces(query, controller.signal)
        .then((results) => {
          setSuggestions(results);
          setActive(-1);
        })
        .catch(() => {});
    }, 250);
    return () => clearTimeout(timer);
  }, [query, picked]);

  const choose = (place) => {
    onChange(place);
    setOpen(false);
  };

  const onKeyDown = (e) => {
    if (!open || !suggestions.length) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (i + 1) % suggestions.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (i <= 0 ? suggestions.length - 1 : i - 1));
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault();
      choose(suggestions[active]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  };

  return (
    <label className="field place-field">
      <span className="field-label">{label}</span>
      <input
        type="text"
        value={query}
        placeholder={placeholder}
        autoComplete="off"
        role="combobox"
        aria-expanded={open && suggestions.length > 0}
        aria-controls={listId}
        onChange={(e) => {
          onChange({ label: e.target.value, lat: null, lon: null });
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={onKeyDown}
        required
      />
      {picked && <span className="place-ok" title="Location confirmed">✓</span>}
      {open && suggestions.length > 0 && (
        <ul className="suggestions" id={listId} role="listbox">
          {suggestions.map((s, i) => (
            <li
              key={`${s.lat},${s.lon}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'active' : ''}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(s);
              }}
            >
              {s.label}
            </li>
          ))}
        </ul>
      )}
    </label>
  );
}
