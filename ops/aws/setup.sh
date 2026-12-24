#!/bin/bash
# Creates what haanji_watch.py needs, once: a locked audit bucket, a signing key, three permissions for the server's role,
# a dashboard and alarms. Safe to run again. Usage: AWS_PROFILE=… INSTANCE_ID=… ROLE=haanji-ec2 ops/aws/setup.sh
set -euo pipefail
export AWS_PAGER="" AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-ap-south-1}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="haanji-audit-$ACCOUNT"; ROLE="${ROLE:-haanji-ec2}"

if ! aws s3api head-bucket --bucket "$BUCKET" >/dev/null 2>&1; then
  aws s3api create-bucket --bucket "$BUCKET" --object-lock-enabled-for-bucket \
    --create-bucket-configuration LocationConstraint="$AWS_DEFAULT_REGION" >/dev/null
fi
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
# seven days, governance mode: an administrator with a special permission can still remove a copy after the demo
aws s3api put-object-lock-configuration --bucket "$BUCKET" \
  --object-lock-configuration 'ObjectLockEnabled=Enabled,Rule={DefaultRetention={Mode=GOVERNANCE,Days=7}}'

KEY=$(aws kms describe-key --key-id alias/haanji-audit --query KeyMetadata.Arn --output text 2>/dev/null || true)
if [ -z "$KEY" ]; then
  KEY=$(aws kms create-key --key-spec ECC_NIST_P256 --key-usage SIGN_VERIFY --description "Signs HaanJi's audit copy" --query KeyMetadata.Arn --output text)
  aws kms create-alias --alias-name alias/haanji-audit --target-key-id "$KEY"
fi

# the server may add a copy, ask for a signature and send numbers. It may not read, change or delete a copy.
aws iam put-role-policy --role-name "$ROLE" --policy-name haanji-watch --policy-document "{
  \"Version\": \"2012-10-17\", \"Statement\": [
    {\"Effect\": \"Allow\", \"Action\": \"s3:PutObject\", \"Resource\": \"arn:aws:s3:::$BUCKET/audit/*\"},
    {\"Effect\": \"Allow\", \"Action\": \"kms:Sign\", \"Resource\": \"$KEY\"},
    {\"Effect\": \"Allow\", \"Action\": \"cloudwatch:PutMetricData\", \"Resource\": \"*\", \"Condition\": {\"StringEquals\": {\"cloudwatch:namespace\": \"HaanJi\"}}}]}"

TOPIC=$(aws sns create-topic --name haanji-alarms --query TopicArn --output text)
alarm() { aws cloudwatch put-metric-alarm --alarm-actions "$TOPIC" --ok-actions "$TOPIC" "$@"; }
# FILL turns a missing minute into 0. Without it the alarm stayed OK for more than six minutes in a test: CloudWatch looks
# back over older minutes for real numbers before it counts a gap as a failure.
alarm --alarm-name haanji-stopped --alarm-description "HaanJi sent no sign of life for three minutes" \
  --evaluation-periods 3 --threshold 1 --comparison-operator LessThanThreshold --treat-missing-data breaching --metrics '[
    {"Id": "alive", "Expression": "FILL(up, 0)", "Label": "Sign of life", "ReturnData": true},
    {"Id": "up", "MetricStat": {"Metric": {"Namespace": "HaanJi", "MetricName": "Up"}, "Period": 60, "Stat": "Sum"}, "ReturnData": false}]'
alarm --alarm-name haanji-server-check --alarm-description "The server failed Amazon's own check" --namespace AWS/EC2 --metric-name StatusCheckFailed \
  --dimensions Name=InstanceId,Value="$INSTANCE_ID" --statistic Maximum --period 60 --evaluation-periods 3 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold
alarm --alarm-name haanji-slow --alarm-description "First audio slower than 2 seconds for five minutes" --namespace HaanJi --metric-name FirstAudioP95Ms \
  --statistic Average --period 300 --evaluation-periods 1 --threshold 2000 --comparison-operator GreaterThanThreshold --treat-missing-data notBreaching
alarm --alarm-name haanji-speech-errors --alarm-description "Speech service errors in five minutes" --namespace HaanJi --metric-name SpeechErrors \
  --statistic Sum --period 300 --evaluation-periods 1 --threshold 5 --comparison-operator GreaterThanThreshold --treat-missing-data notBreaching

python3 - "$AWS_DEFAULT_REGION" "$INSTANCE_ID" > /tmp/haanji-dashboard.$$ <<'P'
import json, sys
region, instance = sys.argv[1:]
def w(title, x, y, metrics, stat="Sum"):
    return {"type": "metric", "x": x, "y": y, "width": 8, "height": 6, "properties": {"title": title, "region": region, "period": 60, "stat": stat, "metrics": metrics}}
h = lambda *names: [["HaanJi", n] for n in names]
print(json.dumps({"widgets": [
    w("Alive (1 = yes)", 0, 0, h("Up")), w("Calls and turns a minute", 8, 0, h("Calls", "Turns")), w("Speed, slowest 5% (ms)", 16, 0, h("FirstAudioP95Ms", "EngineP95Ms"), "Maximum"),
    w("Policy Gate refusals and security events", 0, 6, h("Refusals", "SecurityEvents")), w("Sent to a person", 8, 6, h("Transfers")),
    w("Processor (%)", 16, 6, [["AWS/EC2", "CPUUtilization", "InstanceId", instance]], "Average")]}))
P
aws cloudwatch put-dashboard --dashboard-name HaanJi --dashboard-body "file:///tmp/haanji-dashboard.$$" >/dev/null; rm -f "/tmp/haanji-dashboard.$$"
echo "bucket, key, permissions, dashboard and 4 alarms are ready"
echo "HAANJI_AUDIT_BUCKET=$BUCKET"; echo "HAANJI_AUDIT_KEY=$KEY"; echo "TOPIC=$TOPIC"
