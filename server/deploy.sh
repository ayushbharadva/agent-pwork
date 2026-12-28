#!/bin/bash
# Puts the app on the public server. Run it again after every change: it only updates what is different.
# Before: aws login
#
#   uv run --env-file .env server/deploy.sh
#   SITE=other-name.in uv run --env-file .env server/deploy.sh      with another name. Its DNS must point to the machine
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_REGION=${AWS_REGION:-ap-south-1}   # Mumbai
: "${SARVAM_API_KEY:?is missing. Run with: uv run --env-file .env server/deploy.sh}"
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first, so we always know what is on the server."; exit 1; }

key=~/.ssh/agent-pwork
[ -f $key ] || ssh-keygen -q -t ed25519 -N "" -C agent-pwork -f $key

echo "1. The machine, its address and the place for papers"
# -4: ssh uses IPv4 too. On some networks the Mac has a different address without it, and the machine stays closed
settings=("PublicKey=$(cat $key.pub)" "MyAddress=$(curl -4 -sSf https://checkip.amazonaws.com)/32")
if ! aws cloudformation describe-stacks --stack-name agent-pwork >/dev/null 2>&1; then   # only the first time
  settings+=("ImageId=$(aws ssm get-parameter --query Parameter.Value --output text \
    --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id)")
fi
aws cloudformation deploy --stack-name agent-pwork --template-file server/aws.yml \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset --parameter-overrides "${settings[@]}"
output() { aws cloudformation describe-stacks --stack-name agent-pwork --output text \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue"; }
address=$(output Address)
SITE=${SITE:-pwork.site}
OLD_SITE=${address//./-}.sslip.io              # the first link, made from the address. It leads to the new name

on_server() { ssh -i $key -o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 "ubuntu@$address" "$@"; }
for _ in $(seq 40); do on_server true 2>/dev/null && break; sleep 5; done   # a new machine needs a minute
on_server 'cloud-init status --wait >/dev/null; docker --version'

echo "2. Build here, and copy the finished images. The server is too small to build"
docker compose build --quiet
images=$(mktemp -d)/images.tar
docker save agent-pwork-python agent-pwork-web -o "$images"
# rsync sends only what changed since the last time. If the connection breaks, the next try goes on from there.
for try in 1 2 3 4 5; do
  rsync -z --partial --inplace -e "ssh -i $key" "$images" "ubuntu@$address:images.tar" && break
  [ "$try" -lt 5 ] || { echo "The copy broke off 5 times. The old version is still running."; exit 1; }
  sleep 3
done
rm -r "$(dirname "$images")"
on_server 'docker load -i images.tar'

echo "3. The settings. The server makes its own database password, once"
git archive HEAD docker-compose.yml server | on_server 'mkdir -p app && tar x -C app'
on_server 'umask 077; cd app; [ -f password.env ] || echo "DB_PASSWORD=$(openssl rand -hex 24)" > password.env; cat > .env' <<EOF
SITE=$SITE
OLD_SITE=$OLD_SITE
S3_BUCKET=$(output Papers)
AWS_REGION=$AWS_REGION
SARVAM_API_KEY=$SARVAM_API_KEY
EOF

echo "4. Start"
on_server 'cd app && docker compose --env-file .env --env-file password.env -f docker-compose.yml -f server/docker-compose.yml \
  up -d --wait --no-build --quiet-pull && docker image prune -f >/dev/null'
# Docker does not notice when only the settings file of the front door is new
on_server 'docker exec agent-pwork-https cat /etc/caddy/Caddyfile | cmp -s - app/server/Caddyfile || docker restart agent-pwork-https'
for _ in $(seq 40); do   # the certificate takes a moment
  curl -sSf -o /dev/null "https://$SITE/login" 2>/dev/null && { echo "Ready: https://$SITE"; exit 0; }
  sleep 3
done
echo "The app runs, but https://$SITE does not answer. Look at: docker logs agent-pwork-https"; exit 1
