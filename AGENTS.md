# Versioning

For each change published to main, increment the patch version in
`custom_components/simple_dreams/manifest.json` by one in the same commit.
For example, 1.0.1 becomes 1.0.2. Create a matching annotated Git tag
(`v1.0.2` in this example) on the tested commit and push it with main.
Verify that the remote tag resolves to that commit. Never move existing tags.
