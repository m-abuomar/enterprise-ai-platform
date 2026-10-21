# TLS certificate renewal

Certificates are issued by Let's Encrypt and are valid for 90 days. The renewal job runs twice a day and renews any certificate that expires within 30 days.

After a renewal the reverse proxy must reload its configuration to pick up the new certificate. The renewal hook runs `nginx -s reload` and writes the result to the renewal log.

If renewal fails three times in a row, the alerting system sends a message to the on-call channel.
