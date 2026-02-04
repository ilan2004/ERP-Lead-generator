import logging
import threading
import time
from queue import Queue
import certstream
from termcolor import colored

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

class RealtimeScanner:
    def __init__(self, domain_queue: Queue, target_zones=['.ae', '.in', '.co.in']):
        """
        Initializes the RealtimeScanner to listen to CertStream.
        
        Args:
            domain_queue (Queue): Thread-safe queue to push discovered domains to.
            target_zones (list): List of TLD suffixes to filter for.
        """
        self.domain_queue = domain_queue
        self.target_zones = target_zones
        self.running = False

    def _message_callback(self, message, context):
        """Callback for CertStream messages."""
        if not self.running:
            return

        if message['message_type'] == "heartbeat":
            return

        if message['message_type'] == "certificate_update":
            all_domains = message['data']['leaf_cert']['all_domains']
            
            for domain in all_domains:
                # Check if domain ends with any of our target zones
                # We specifically look for the end of the string to avoid false positives
                if any(domain.endswith(zone) for zone in self.target_zones):
                    # Filter out wildcards and sub-sub domains if overly deep (optional heuristic)
                    if domain.startswith('*.'):
                        domain = domain[2:]
                    
                    logger.info(colored(f"[Realtime HIT] Found: {domain}", "green"))
                    self.domain_queue.put({
                        "domain": domain,
                        "source": "realtime_certstream",
                        "timestamp": time.time()
                    })

    def start(self):
        """Starts the CertStream listener in a separate thread/blocking call."""
        logger.info(f"Starting Realtime Scanner for zones: {self.target_zones}")
        self.running = True
        # CertStream is blocking, so we might want to run it directly if it's the main thread,
        # or handle threading upstream. Here we assume this method blocks.
        try:
            certstream.listen_for_events(self._message_callback, url='wss://certstream.calidog.io/')
        except Exception as e:
            logger.error(f"CertStream connection failed: {e}")
            # Simple retry logic could go here
            time.sleep(5)
            if self.running:
                self.start()

    def stop(self):
        self.running = False
