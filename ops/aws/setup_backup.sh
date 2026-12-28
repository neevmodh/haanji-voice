#!/bin/bash
# Creates, once: a private backup bucket (copies go after 7 days), a CloudTrail record of who did what in the account, and an
# email address for the alarms. Safe to run again. Usage: AWS_PROFILE=… ALARM_EMAIL=… ROLE=haanji-ec2 ops/aws/setup_backup.sh
set -euo pipefail
export AWS_PAGER="" AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-ap-south-1}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text); ROLE="${ROLE:-haanji-ec2}"
BACKUP="haanji-backup-$ACCOUNT"; TRAIL="haanji-trail-$ACCOUNT"
TRAIL_ARN="arn:aws:cloudtrail:$AWS_DEFAULT_REGION:$ACCOUNT:trail/haanji"

bucket() {   # name, days to keep
  aws s3api head-bucket --bucket "$1" >/dev/null 2>&1 || aws s3api create-bucket --bucket "$1" --create-bucket-configuration LocationConstraint="$AWS_DEFAULT_REGION" >/dev/null
  aws s3api put-public-access-block --bucket "$1" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  aws s3api put-bucket-lifecycle-configuration --bucket "$1" --lifecycle-configuration "{\"Rules\": [{\"ID\": \"expire\", \"Status\": \"Enabled\", \"Filter\": {\"Prefix\": \"\"}, \"Expiration\": {\"Days\": $2}, \"AbortIncompleteMultipartUpload\": {\"DaysAfterInitiation\": 1}}]}" >/dev/null
}
tls() { echo "{\"Sid\": \"OnlyTLS\", \"Effect\": \"Deny\", \"Principal\": \"*\", \"Action\": \"s3:*\", \"Resource\": [\"arn:aws:s3:::$1\", \"arn:aws:s3:::$1/*\"], \"Condition\": {\"Bool\": {\"aws:SecureTransport\": \"false\"}}}"; }

bucket "$BACKUP" 7
aws s3api put-bucket-policy --bucket "$BACKUP" --policy "{\"Version\": \"2012-10-17\", \"Statement\": [$(tls "$BACKUP")]}"
# the server may only add a copy
aws iam put-role-policy --role-name "$ROLE" --policy-name haanji-backup --policy-document "{\"Version\": \"2012-10-17\", \"Statement\": [{\"Effect\": \"Allow\", \"Action\": \"s3:PutObject\", \"Resource\": \"arn:aws:s3:::$BACKUP/nightly/*\"}]}"

bucket "$TRAIL" 90
aws s3api put-bucket-policy --bucket "$TRAIL" --policy "{\"Version\": \"2012-10-17\", \"Statement\": [$(tls "$TRAIL"),
  {\"Effect\": \"Allow\", \"Principal\": {\"Service\": \"cloudtrail.amazonaws.com\"}, \"Action\": \"s3:GetBucketAcl\", \"Resource\": \"arn:aws:s3:::$TRAIL\", \"Condition\": {\"StringEquals\": {\"aws:SourceArn\": \"$TRAIL_ARN\"}}},
  {\"Effect\": \"Allow\", \"Principal\": {\"Service\": \"cloudtrail.amazonaws.com\"}, \"Action\": \"s3:PutObject\", \"Resource\": \"arn:aws:s3:::$TRAIL/AWSLogs/$ACCOUNT/*\", \"Condition\": {\"StringEquals\": {\"s3:x-amz-acl\": \"bucket-owner-full-control\", \"aws:SourceArn\": \"$TRAIL_ARN\"}}}]}"
aws cloudtrail get-trail --name haanji >/dev/null 2>&1 || aws cloudtrail create-trail --name haanji --s3-bucket-name "$TRAIL" --is-multi-region-trail --enable-log-file-validation >/dev/null
aws cloudtrail start-logging --name haanji

if [ -n "${ALARM_EMAIL:-}" ]; then
  TOPIC=$(aws sns create-topic --name haanji-alarms --query TopicArn --output text)
  aws sns list-subscriptions-by-topic --topic-arn "$TOPIC" --query 'Subscriptions[].Endpoint' --output text | grep -qF "$ALARM_EMAIL" ||
    aws sns subscribe --topic-arn "$TOPIC" --protocol email --notification-endpoint "$ALARM_EMAIL" >/dev/null
fi
echo "backup bucket, CloudTrail and alarm email are ready"; echo "HAANJI_BACKUP_BUCKET=$BACKUP"
