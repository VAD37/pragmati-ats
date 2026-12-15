// Nav items the specs name but this build does not have (contract I4): the item's name and one tag. Nothing else.
import { useParams } from 'react-router-dom';
import { useSoonTitle } from '../components/Shell';
import { PageHead, Tag } from '../components/ui';
import { S } from '../strings';

export function Soon() {
  const { key = '' } = useParams();
  return <div className="page"><PageHead title={useSoonTitle(key)} /><div><Tag>{S.comingSoon}</Tag></div></div>;
}
