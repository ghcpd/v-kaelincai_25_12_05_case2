"""Mock external appointment provider API
Simulates success, transient failures, delays, and permanent failures."""
import time
from typing import Dict, Any

class MockAppointmentProvider:
    def __init__(self):
        self.calls = {}

    def provision(self, appt: Dict[str, Any]) -> Dict[str, Any]:
        appt_id = appt.get('id')
        self.calls.setdefault(appt_id, 0)
        self.calls[appt_id] += 1

        # Simulate behaviors based on id
        if appt_id == 'appt-transient-failure':
            if self.calls[appt_id] < 3:
                # transient network failure
                raise RuntimeError('TransientProviderError')
            return {'status': 'provisioned', 'external_id': f"ext-{appt_id}"}

        # Permanent failure for provider prov-3 or specific id
        if appt.get('provider') == 'prov-3' or appt_id == 'appt-downstream-fail':
            # Permanent failure
            raise RuntimeError('PermanentProviderError')

        if appt_id == 'appt-heavy':
            time.sleep(0.2)  # delay
            return {'status': 'provisioned', 'external_id': f"ext-{appt_id}"}

        if appt_id == 'appt-timeout':
            # simulate a timeout on first two calls
            if self.calls[appt_id] < 3:
                raise TimeoutError('ProviderTimeout')
            return {'status': 'provisioned', 'external_id': f"ext-{appt_id}"}

        # Default success
        return {'status': 'provisioned', 'external_id': f"ext-{appt_id}"}
