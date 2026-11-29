"""Incident-level assessment; never changes a flow's model label."""

def assess_scan(alert, predictions):
    ports = set(alert['destination_ports'])
    matches = [p for p in predictions if
               p.get('source_ip') == alert['source_ip'] and
               p.get('destination_ip') == alert['destination_ip'] and
               p.get('destination_port') in ports]
    return {
        'assessment': 'PortScan',
        'status': 'suspected',
        'detection_method': 'behavioral',
        'behavioral_evidence': alert,
        'same_batch_ai_candidates': matches,
        'association_scope': 'same capture batch, directional IP pair and destination port; not exact connection attribution',
        'ai_agrees_on_attack': any(p['predicted_class'] != 'Normal' for p in matches),
        'ai_agrees_on_type': any(p['predicted_class'] == 'PortScan' for p in matches),
    }
