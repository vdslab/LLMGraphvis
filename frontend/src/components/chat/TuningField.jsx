import clsx from 'clsx';
import { formatValue, percent } from '../../utils/parameterTuning';

const SliderTrack = ({ id, field, value, current, suggested, text, onChange }) => {
  const currentAt = percent(current, field);
  const suggestedAt = percent(suggested, field);
  return (
    <div className="parameter-tuning__track">
      <input id={id} type="range" min={field.minimum} max={field.maximum}
        step={field.step ?? 'any'} value={value ?? field.minimum}
        onChange={(event) => onChange(event.target.value)} />
      {currentAt && (
        <span className="parameter-tuning__marker parameter-tuning__marker--current"
          style={{ left: currentAt }} title={`${text.current} ${formatValue(current, field)}`} />
      )}
      {suggestedAt && suggested !== current && (
        <span className="parameter-tuning__marker parameter-tuning__marker--suggested"
          style={{ left: suggestedAt }} title={`${text.suggested} ${formatValue(suggested, field)}`} />
      )}
    </div>
  );
};

/**
 * One tunable argument: the draft value being edited, with the applied
 * (`current`) and `suggested` values marked beside it.
 */
const TuningField = ({ id, field, value, current, suggested, dirty, text, onChange }) => {
  const isSlider = field.kind === 'slider';
  return (
    <div className={clsx('parameter-tuning__field', dirty && 'is-dirty')}>
      <div className="parameter-tuning__field-head">
        {field.label ? (
          <>
            <label htmlFor={id} className="parameter-tuning__label">{field.label}</label>
            <code className="parameter-tuning__argument parameter-tuning__argument--minor"
              title={field.tool}>{field.argument}</code>
          </>
        ) : (
          <>
            <label htmlFor={id} className="parameter-tuning__argument">{field.argument}</label>
            <span className="parameter-tuning__tool">{field.tool}</span>
          </>
        )}
        {dirty && <span className="parameter-tuning__badge">{text.unapplied}</span>}
      </div>
      {field.description && (
        <p className="parameter-tuning__description"
          title={field.tool_description && field.tool_description !== field.description
            ? field.tool_description : undefined}>
          {field.description}
        </p>
      )}

      {field.kind === 'select' ? (
        <select id={id} className="parameter-tuning__select" value={value ?? ''}
          onChange={(event) => onChange(event.target.value)}>
          {field.options.map((option) => <option key={option} value={option}>{option}</option>)}
        </select>
      ) : (
        <div className="parameter-tuning__control">
          {isSlider && (
            <SliderTrack id={id} field={field} value={value} current={current}
              suggested={suggested} text={text} onChange={onChange} />
          )}
          <input
            id={isSlider ? undefined : id}
            aria-label={isSlider ? text.valueOf(field.label ?? field.argument) : undefined}
            type="number" className="parameter-tuning__number"
            min={field.minimum ?? undefined} max={field.maximum ?? undefined}
            step={field.step ?? 'any'} value={value ?? ''}
            onChange={(event) => onChange(event.target.value)}
          />
        </div>
      )}

      {isSlider && (field.low_label || field.high_label) && (
        <div className="parameter-tuning__ends" aria-hidden="true">
          <span>{field.low_label && `← ${field.low_label}`}</span>
          <span>{field.high_label && `${field.high_label} →`}</span>
        </div>
      )}
      <p className="parameter-tuning__meta">
        {field.kind !== 'select' && field.minimum != null && (
          <span>{text.range} {formatValue(field.minimum, field)}–{formatValue(field.maximum, field)}{field.step ? ` · ${text.step} ${field.step}` : ''}</span>
        )}
        <span>{text.current} <code>{formatValue(current, field)}</code></span>
        {suggested !== current && (
          <span className="parameter-tuning__suggested">{text.suggested} <code>{formatValue(suggested, field)}</code></span>
        )}
      </p>
      {field.rationale && <p className="parameter-tuning__rationale">{field.rationale}</p>}
    </div>
  );
};

export default TuningField;
