"""
Page 8 — S.A.R.A. Database Diagnostics.

S.A.R.A. presides over her own deck: the floating head pulses while a
validation sweep runs, the pipeline checklist and consolidated issues
render below, and the full report is available as a selectable textarea
and a downloadable file (strictly more useful than the old clipboard
hack, and it needs no JavaScript).
"""

from datetime import datetime

from API.utils.WebRuntime import Blueprint, Response, redirect, request

from ..context import get_context
from ..html import card, esc, form, link_button, submit_button
from ..svg import sara_head
from .pages import register_builder

bp = Blueprint('diagnostics', __name__)

_LEVEL_CHIPS = {
    'CRITICAL': 'bad', 'ERROR': 'bad', 'WARNING': 'warn', 'INFO': '',
}


def _issue_rows(issues):
    rows = []
    for issue in issues:
        level = str(issue.get('level', 'INFO')).upper()
        chip = _LEVEL_CHIPS.get(level, '')
        rows.append(
            '<tr>'
            f'<td><span class="status-chip {chip}">{esc(level)}</span></td>'
            f'<td>{esc(issue.get("step", ""))}</td>'
            f'<td>{esc(issue.get("message", ""))}'
            + (f'<br><span class="mono">{esc(issue.get("suggestion"))}</span>'
               if issue.get('suggestion') else '')
            + '</td></tr>'
        )
    return ''.join(rows)


def _pipeline_card(ctx):
    status = ctx.logic.get_pipeline_status() or {}
    completed = status.get('completed_steps') or []
    current = status.get('current_step')
    percentage = status.get('completion_percentage', 0)
    mode = 'Cutless' if status.get('is_cutless_mode') else 'Traditional'

    rows = ''.join(
        f'<tr><td><span class="status-chip">&#10003;</span></td><td>{esc(step)}</td></tr>'
        for step in completed
    )
    if current:
        rows += (f'<tr><td><span class="status-chip warn">&#9654;</span></td>'
                 f'<td>{esc(current)} <span class="mono">(next)</span></td></tr>')
    if not rows:
        rows = '<tr><td colspan="2">No pipeline steps completed yet.</td></tr>'

    return card(
        f'<p>Mode: <b>{esc(mode)}</b> &nbsp;|&nbsp; Pipeline '
        f'<b>{percentage:.1f}%</b> complete '
        f'({len(completed)}/{status.get("total_steps", "?")} steps)</p>'
        f'<table class="grid">{rows}</table>',
        title='Pipeline Status',
    )


def _build_report(ctx):
    """Plain-text report for the textarea and the download — bug-report ready."""
    lines = [
        'S.A.R.A. DATABASE DIAGNOSTICS REPORT',
        f'Generated: {datetime.now().isoformat(timespec="seconds")}',
        '=' * 60,
    ]
    status = ctx.logic.get_pipeline_status() or {}
    lines.append(f'Mode: {"Cutless" if status.get("is_cutless_mode") else "Traditional"}')
    lines.append(f'Pipeline: {status.get("completion_percentage", 0):.1f}% '
                 f'({len(status.get("completed_steps") or [])}/{status.get("total_steps", "?")} steps)')
    for step in status.get('completed_steps') or []:
        lines.append(f'  [x] {step}')
    if status.get('current_step'):
        lines.append(f'  [>] {status["current_step"]} (next)')

    results = ctx.logic.get_validation_results()
    if results:
        summary = results.get('summary', {})
        lines += ['', 'VALIDATION SUMMARY', '-' * 60,
                  summary.get('summary_text', 'n/a'), '']
        lines += ['ISSUES', '-' * 60]
        issues = results.get('issues') or []
        if not issues:
            lines.append('No issues found.')
        for issue in issues:
            lines.append(f'[{issue.get("level", "?")}] {issue.get("step", "?")}: '
                         f'{issue.get("message", "")}')
            if issue.get('details'):
                lines.append(f'    details: {issue["details"]}')
            if issue.get('suggestion'):
                lines.append(f'    fix: {issue["suggestion"]}')
    else:
        lines += ['', 'No validation run yet.']

    errors = ctx.logic.get_error_summary() or {}
    if errors:
        lines += ['', 'ERROR HISTORY SUMMARY', '-' * 60]
        for level, count in errors.items():
            lines.append(f'{level}: {count}')
    return '\n'.join(lines)


def page8(ctx, page_id):
    awaiting = request.args.get('await') == '1'
    results = ctx.logic.get_validation_results()

    stage_class = 'sara-stage validating' if awaiting and results is None else 'sara-stage'
    body = f'<div class="{stage_class}">{sara_head()}</div>'
    body += ('<p class="page-subtitle gold-shimmer">System Analysis and Reporting '
             'Assistant</p>')

    controls = (
        '<div class="btn-row">'
        + form('/api/diag/validate', submit_button('Run Full Validation'))
        + link_button('Refresh Status', '/page/8', kind='utility')
        + link_button('Download Report', '/api/diag/report.txt', kind='utility')
        + form('/api/diag/clear-errors', submit_button('Clear Error History', kind='danger'))
        + '</div>'
    )
    body += card(controls, title='Diagnostics Controls')
    # While a sweep is running, skip the pipeline card: building it constructs
    # a full DatabaseValidator (20 validators + ~20 table checks), which the
    # 3-second poll would otherwise pay on every refresh.
    if not (awaiting and results is None):
        body += _pipeline_card(ctx)

    refresh = None
    if results:
        summary = results.get('summary', {})
        issues = results.get('issues') or []
        issue_table = (
            f'<table class="grid"><tr><th>Level</th><th>Step</th><th>Finding</th></tr>'
            f'{_issue_rows(issues)}</table>'
            if issues else '<p><span class="status-chip">&#10003;</span> No anomalies detected.</p>'
        )
        body += card(
            f'<p>{esc(summary.get("summary_text", ""))}</p>{issue_table}',
            title='Validation Results',
        )
        body += card(
            '<p>Select-all in the box below and copy it into a bug report, or use '
            'Download Report above.</p>'
            f'<textarea class="report" readonly>{esc(_build_report(ctx))}</textarea>',
            title='Full Report',
        )
    elif awaiting:
        body += card('<p>S.A.R.A. is sweeping all 20 validators. Results will '
                     'appear here automatically.</p>', title='Validation Running')
        refresh = '3'
    else:
        body += card('<p>No validation run yet. Run Full Validation to have '
                     'S.A.R.A. sweep every pipeline step and integrity check.</p>',
                     title='Validation Results')

    return body, refresh


@bp.route('/api/diag/validate', methods=['POST'])
def diag_validate():
    ctx = get_context()
    ctx.logic.validate_database()
    return redirect('/page/8?await=1')


@bp.route('/api/diag/report.txt')
def diag_report():
    ctx = get_context()
    return Response(
        _build_report(ctx),
        mimetype='text/plain',
        headers={'Content-Disposition':
                 f'attachment; filename="sara_report_{datetime.now():%Y%m%d_%H%M%S}.txt"'},
    )


@bp.route('/api/diag/clear-errors', methods=['POST'])
def diag_clear_errors():
    ctx = get_context()
    ctx.logic.clear_error_history()
    ctx.logic.clear_error_messages()
    return redirect('/page/8')


register_builder(8, page8)
