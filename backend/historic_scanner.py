import logging
import requests
import time
from queue import Queue
from termcolor import colored
import pandas as pd
from urllib.parse import quote

# Configure logging
logger = logging.getLogger(__name__)

class HistoricScanner:
    def __init__(self, domain_queue: Queue, target_zones=['ae', 'in', 'co.in']):
        """
        Initializes the HistoricScanner to query crt.sh.
        
        Args:
            domain_queue (Queue): Thread-safe queue to push discovered domains to.
            target_zones (list): List of TLD suffixes (without dot) to search for.
        """
        self.domain_queue = domain_queue
        self.target_zones = target_zones

    def fetch_domains_from_crtsh(self, zone):
        """
        Queries crt.sh for a specific zone.
        Note: crt.sh can be slow and may time out.
        """
        logger.info(f"Querying crt.sh for active certificates in .{zone}...")
        
        # SQL for crt.sh to get recent certificates
        # We limit to avoid massive timeouts, looking for certificates
        # This is a broad search.
        query = f"%.{zone}"
        url = f"https://crt.sh/?q={query}&output=json"
        
        try:
            # Add a user-agent to avoid being blocked
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
            response = requests.get(url, headers=headers, timeout=60)
            
            if response.status_code == 200:
                data = response.json()
                # Use pandas to efficiently process the list
                df = pd.DataFrame(data)
                
                if not df.empty and 'name_value' in df.columns:
                    # 'name_value' contains the domain name(s)
                    # It might contain newlines for multiple SANs
                    domains = set()
                    for entry in df['name_value']:
                        # entries can be multi-line
                        parts = entry.split('\n')
                        for part in parts:
                            if any(part.endswith(f".{z}") for z in self.target_zones):
                                domains.add(part)
                    
                    logger.info(colored(f"[Historic HIT] Found {len(domains)} unique domains for .{zone}", "cyan"))
                    
                    for domain in domains:
                        # Clean domain
                        if domain.startswith('*.'):
                            domain = domain[2:]
                            
                        self.domain_queue.put({
                            "domain": domain,
                            "source": "historic_crtsh",
                            "timestamp": time.time()
                        })
                else:
                    logger.warning(f"No domains found in crt.sh response for .{zone}")
            else:
                logger.error(f"crt.sh returned status code {response.status_code}")

        except Exception as e:
            logger.error(f"Error fetching from crt.sh: {e}")

    def run_scan(self):
        """Runs the scan for all target zones."""
        for zone in self.target_zones:
            self.fetch_domains_from_crtsh(zone)
            # Be nice to the API
            time.sleep(2)
